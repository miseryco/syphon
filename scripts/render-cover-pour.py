"""Bake and render the looping amber pour on the Syphon cover in Blender 5.3.

    blender -b -t 8 --python-exit-code 1 -P scripts/render-cover-pour.py

The inflow surges once per loop, so every loop of the simulation repeats the
same splash. The frames after the loop cross-fade into its first frames, and
each frame layers the splash from a third and two thirds of a loop later, so a
crown is always rising or falling. The script writes the loop as a grid of
frames to public/art/cover-pour-loop.webp and its first frame to
public/art/cover-pour.webp. shared/cover-pool.js plays the grid at 30 fps and
starts a ripple in the pool canvas as each crown spreads.

The bake, EXR passes and frames live in a temporary directory. To retain them,
specify -- --cache /tmp/syphon-cover-pour, then add --reuse-cache to render
again without baking, or --reuse-frames to cut the jet and splash out of the
rendered passes again without rendering.
"""

import argparse
import gzip
import math
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np
import OpenImageIO as oiio
from mathutils import Vector

PROJECT = Path(__file__).resolve().parents[1]
DOMAIN = (2.4, 1.4, 1.44)
DOMAIN_CENTER_Z = 0.72
# A deep pool absorbs the jet. Shallow pools rebound off the floor and slosh.
POOL_DEPTH = 0.45
# Outflow strips at the walls skim wave crests and the jet's added volume.
WEIR = 0.035
SIM_FPS = 48
# The page plays one simulated frame per 30 fps frame, so the pour runs at 5/8 speed.
LOOP = 36
FADE = 8
# The jet lands near frame 13 and settles before the tank's reflections return.
WARMUP = 28
FRAMES = WARMUP + LOOP + FADE
# Faster surges bead the stream, and a steady jet enters the pool without a
# splash, so each loop layers one surge's splash three times, evenly delayed.
CROWNS = 3
RENDER_WIDTH, RENDER_HEIGHT = 960, 480
ORTHO_SCALE = 1.84
CAMERA_OFFSET = Vector((0, -5, 0.83))
# The page waterline is the top edge of this row in the render, directly below the jet.
WATERLINE = 350
# Rows above the waterline in which the jet and crown reach down to the pool.
SPLASH_BASE = 40
# A surge raises the simulated crown almost a jet's width. The render lowers the
# crown's lip to this share of its height, and its inner wall a little less.
CROWN_HEIGHT = 0.5
COLUMNS = 6
# The page draws 160 x 175 cells.
CELL_WIDTH = 160


def inflow(phase):
    """Inflow velocity at a phase of the loop: one surge and a slight sway."""
    pulse = (0.5 - 0.5 * math.cos(math.tau * phase)) ** 2
    return (
        0.03 * math.sin(math.tau * phase),
        0.02 * math.cos(2 * math.tau * phase),
        -1.72 * (0.9 + 0.35 * pulse),
    )


def bake(cache):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    def box(name, center, size):
        bpy.ops.mesh.primitive_cube_add(size=1, location=center)
        obj = bpy.context.object
        obj.name = name
        obj.dimensions = size
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        return obj

    def flow(obj, kind):
        mod = obj.modifiers.new("Liquid source", "FLUID")
        mod.fluid_type = "FLOW"
        fs = mod.flow_settings
        fs.flow_type = "LIQUID"
        fs.flow_behavior = kind
        obj.hide_render = True
        obj.display_type = "WIRE"
        return fs

    width, depth, _ = DOMAIN
    pool = box(
        "Initial water level",
        (0, 0, POOL_DEPTH / 2),
        (width - 0.02, depth - 0.02, POOL_DEPTH),
    )
    flow(pool, "GEOMETRY")
    top = POOL_DEPTH + WEIR
    for i, (x, y, sx, sy) in enumerate(
        [
            (0, depth / 2 - 0.04, width, 0.08),
            (0, 0.04 - depth / 2, width, 0.08),
            (width / 2 - 0.04, 0, 0.08, depth),
            (0.04 - width / 2, 0, 0.08, depth),
        ]
    ):
        weir = box(f"Wave absorber {i + 1}", (x, y, (top + DOMAIN[2]) / 2), (sx, sy, DOMAIN[2] - top))
        flow(weir, "OUTFLOW")
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48, radius=0.063, depth=0.105, location=(0, 0, 1.245)
    )
    feed = bpy.context.object
    feed.name = "Surging circular jet"
    fs = flow(feed, "INFLOW")
    fs.use_initial_velocity = True
    for frame in range(1, FRAMES + 1):
        fs.velocity_coord = inflow((frame - WARMUP) / LOOP)
        fs.keyframe_insert(data_path="velocity_coord", frame=frame)
    domain = box("FLIP domain", (0, 0, DOMAIN_CENTER_Z), DOMAIN)
    mod = domain.modifiers.new("FLIP surface reconstruction", "FLUID")
    mod.fluid_type = "DOMAIN"
    ds = mod.domain_settings
    ds.domain_type = "LIQUID"
    ds.simulation_method = "FLIP"
    ds.resolution_max = 160
    ds.cache_type = "ALL"
    ds.cache_directory = str(cache)
    ds.cache_frame_end = FRAMES
    ds.cache_mesh_format = "BOBJECT"
    ds.use_mesh = True
    ds.mesh_scale = 2
    ds.mesh_particle_radius = 1.7
    ds.mesh_smoothen_pos = 2
    ds.mesh_smoothen_neg = 2
    ds.flip_ratio = 0.94
    ds.particle_randomness = 0.07
    ds.timesteps_min = 2
    ds.timesteps_max = 6
    scene.render.fps = SIM_FPS
    scene.frame_end = FRAMES
    bpy.ops.wm.save_as_mainfile(filepath=str(cache / "setup.blend"))
    if bpy.ops.fluid.bake_all() != {"FINISHED"}:
        raise RuntimeError("Mantaflow could not complete the liquid bake")


def read_surface(cache, frame):
    """Return points, normals and triangles of a baked liquid surface."""
    # BOBJ uses simulation-space units with one unit per longest domain dimension.
    with gzip.open(cache / "mesh" / f"fluid_mesh_{frame:04d}.bobj.gz", "rb") as handle:

        def array(dtype):
            (count,) = struct.unpack("<i", handle.read(4))
            return np.frombuffer(handle.read(12 * count), dtype=dtype).reshape(count, 3)

        points = array("<f4") * max(DOMAIN) + np.array(
            [0, 0, DOMAIN_CENTER_Z], dtype=np.float32
        )
        normals = array("<f4")
        triangles = array("<i4")
    if len(points) < 1000 or len(triangles) < 1000:
        raise ValueError(f"Expected a resolved FLIP surface in frame {frame}.")
    return points, normals, triangles


def pool_level(points, normals):
    """Median height of the pool surface just beyond the splash."""
    radius = np.hypot(points[:, 0], points[:, 1])
    level = (radius > 0.35) & (radius < 0.6) & (normals[:, 2] > 0.95) & (points[:, 2] > POOL_DEPTH / 2)
    return float(np.median(points[level, 2]))


def jet_axis(points, level):
    """Centre of the jet above the splash, at the pool level."""
    height = points[:, 2] - level
    jet = (height > 0.12) & (height < 0.2) & (np.hypot(points[:, 0], points[:, 1]) < 0.12)
    return (float(points[jet, 0].mean()), float(points[jet, 1].mean()), level)


def lower_crown(points, axis):
    """Scale the crown's height above the pool, leaving the jet and the pool's troughs."""
    x, y, level = axis
    height = points[:, 2] - level
    spread = np.clip((np.hypot(points[:, 0] - x, points[:, 1] - y) - 0.062) / 0.023, 0, 1)
    # The jet is wider than its axis distance in places, so leave it alone above the crown.
    near = 1 - np.clip((height - 0.12) / 0.08, 0, 1)
    weight = spread * spread * (3 - 2 * spread) * near * near * (3 - 2 * near)
    lowered = points.copy()
    lowered[:, 2] = level + np.where(height > 0, height * (1 - (1 - CROWN_HEIGHT) * weight), height)
    return lowered


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    liquid = bpy.data.objects.new("Baked pour and pool", bpy.data.meshes.new("Empty"))
    scene.collection.objects.link(liquid)

    def shader(name):
        material = bpy.data.materials.new(name)
        material.use_nodes = True
        material.node_tree.nodes.clear()
        return material

    def graph(tree):
        def node(kind):
            return tree.nodes.new(kind)

        def link(a, b):
            tree.links.new(a, b)

        return node, link

    mat = shader("Amber liquid at the cobalt waterline")
    node, link = graph(mat.node_tree)
    out = node("ShaderNodeOutputMaterial")
    water = node("ShaderNodeBsdfPrincipled")
    water.inputs["Base Color"].default_value = (1, 0.50, 0.12, 1)
    water.inputs["Roughness"].default_value = 0.055
    water.inputs["IOR"].default_value = 1.345
    water.inputs["Transmission Weight"].default_value = 0.92
    geo = node("ShaderNodeNewGeometry")
    xy = node("ShaderNodeVectorMath")
    xy.operation = "MULTIPLY"
    xy.inputs[1].default_value = (1, 1.35, 0)
    link(geo.outputs["Position"], xy.inputs[0])
    radius = node("ShaderNodeVectorMath")
    radius.operation = "LENGTH"
    link(xy.outputs[0], radius.inputs[0])

    def ramp(signal, lo, hi, descending=False):
        r = node("ShaderNodeMapRange")
        r.interpolation_type = "SMOOTHERSTEP"
        r.inputs["From Min"].default_value = lo
        r.inputs["From Max"].default_value = hi
        if descending:
            r.inputs["To Min"].default_value = 1
            r.inputs["To Max"].default_value = 0
        link(signal, r.inputs[0])
        return r.outputs[0]

    def math_node(operation, a, b):
        m = node("ShaderNodeMath")
        m.operation = operation
        link(a, m.inputs[0])
        link(b, m.inputs[1])
        return m.outputs[0]

    # Keep the jet to the waterline and the crown a surge raises around it. The pool
    # and the rings that leave the crown belong to the page's pool canvas. Measure
    # heights as simulated, before the crown is lowered.
    rise = node("ShaderNodeAttribute")
    rise.attribute_name = "Rise"
    jet = ramp(radius.outputs["Value"], 0.06, 0.1, True)
    raised = ramp(rise.outputs["Fac"], 0.01, 0.04)
    crown = math_node("MULTIPLY", raised, ramp(radius.outputs["Value"], 0.18, 0.3, True))

    def output(name, value):
        aov = scene.view_layers[0].aovs.add()
        aov.name = name
        aov.type = "VALUE"
        mask = node("ShaderNodeOutputAOV")
        mask.aov_name = name
        link(value, mask.inputs["Value"])

    output("Splash", math_node("MAXIMUM", jet, crown))
    # Copies of the splash leave out their own jet, and the crown in front of the jet
    # passes in front of the jet they are copied onto. The jet sways a little, so
    # measure from its own axis. In the rows that are copied, its surface lies within
    # 0.0585 of the axis and the crown begins beyond 0.065.
    axis = node("ShaderNodeVectorMath")
    axis.name = "Jet axis"
    axis.operation = "SUBTRACT"
    link(geo.outputs["Position"], axis.inputs[0])
    flat = node("ShaderNodeVectorMath")
    flat.operation = "MULTIPLY"
    flat.inputs[1].default_value = (1, 1, 0)
    link(axis.outputs[0], flat.inputs[0])
    off_axis = node("ShaderNodeVectorMath")
    off_axis.operation = "LENGTH"
    link(flat.outputs[0], off_axis.inputs[0])
    toward = node("ShaderNodeSeparateXYZ")
    link(axis.outputs[0], toward.inputs[0])
    output("Jet", ramp(off_axis.outputs["Value"], 0.059, 0.064, True))
    output("Front", math_node("MULTIPLY", crown, ramp(toward.outputs["Y"], -0.075, -0.06, True)))
    # The crown term also covers the jet, which falls straight into the pool.
    output("Crown", math_node("MULTIPLY", crown, ramp(off_axis.outputs["Value"], 0.059, 0.064)))
    link(water.outputs[0], out.inputs["Surface"])

    world = bpy.data.worlds.new("Amber floor and cobalt studio")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes.clear()
    node, link = graph(world.node_tree)
    # Build an HDR studio with a warm floor, a blue vault and three vertical stripboxes.
    # The real interface reflects and refracts the bright cards into moving highlights.
    h, w = 512, 1024
    yy, xx = np.mgrid[0:h, 0:w]
    az = ((xx + 0.5) / w - 0.5) * 2 * math.pi
    el = ((yy + 0.5) / h - 0.5) * math.pi

    def smooth(t):
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)

    def blend(a, b, t):
        return a + (b - a) * t[..., None]

    base = blend(
        np.array([1.1, 0.37, 0.075]),
        np.array([0.025, 0.04, 0.25]),
        smooth((el + 0.06) / 0.19),
    )
    base = blend(base, np.array([0.6, 0.66, 0.85]), smooth((el - 0.47) / 0.83))
    # Negative fill around the turntable produces darker, refracted amber edges.
    azimuth_fill = 0.56 + 0.31 * np.cos(5 * az - 0.5) + 0.13 * np.cos(9 * az + 0.2)
    base *= azimuth_fill[..., None]
    for angle, halfwidth, low, high, strength, color in [
        (81, 4, -55, 84, 4.5, (1, 0.89, 0.72)),
        (-101, 2.25, -30, 80, 7.5, (0.86, 0.93, 1)),
        (-56, 2, -20, 65, 1.6, (1, 0.63, 0.28)),
        (167, 8, -3, 72, 2.7, (1, 0.74, 0.48)),
    ]:
        delta = np.abs((np.degrees(az) - angle + 180) % 360 - 180)
        panel = (
            (1 - smooth((delta - halfwidth) / 3))
            * smooth((np.degrees(el) - low) / 5)
            * (1 - smooth((np.degrees(el) - high) / 5))
        )
        base += panel[..., None] * strength * np.array(color)
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = base
    env = bpy.data.images.new(
        "HDR product studio", width=w, height=h, alpha=True, float_buffer=True
    )
    env.colorspace_settings.name = "Non-Color"
    env.pixels.foreach_set(rgba.ravel())
    env.update()
    tex = node("ShaderNodeTexEnvironment")
    tex.image = env
    bg = node("ShaderNodeBackground")
    link(tex.outputs[0], bg.inputs[0])
    wout = node("ShaderNodeOutputWorld")
    link(bg.outputs[0], wout.inputs[0])

    def aim(obj, point):
        obj.rotation_euler = (
            (Vector(point) - obj.location).to_track_quat("-Z", "Y").to_euler()
        )

    def area(name, loc, target, size, height, power, color):
        light = bpy.data.lights.new(name, "AREA")
        light.energy = power
        light.shape = "RECTANGLE"
        light.size = size
        light.size_y = height
        light.color = color
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = loc
        aim(obj, target)

    area("Left strip", (-1.6, -0.8, 1.7), (0, 0, 0.65), 0.62, 2.6, 74, (1, 0.87, 0.69))
    area(
        "Narrow cool rim",
        (1.2, 0.6, 1.75),
        (0, 0, 0.65),
        0.23,
        1.65,
        94,
        (0.83, 0.9, 1),
    )
    area("Overhead", (0, 1.5, 2.6), (0, 0, 0.22), 1.7, 0.46, 80, (1, 0.85, 0.65))
    scene.camera = bpy.data.objects.new(
        "Orthographic product camera",
        bpy.data.cameras.new("Orthographic product camera"),
    )
    scene.collection.objects.link(scene.camera)
    scene.camera.location = CAMERA_OFFSET
    aim(scene.camera, (0, 0, 0))
    scene.camera.data.type = "ORTHO"
    scene.camera.data.ortho_scale = ORTHO_SCALE
    scene.render.engine = "CYCLES"
    scene.render.film_transparent = True
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 8
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        devices = prefs.get_devices_for_type("METAL")
        if any(d.type == "METAL" for d in devices):
            for device in devices:
                device.use = device.type == "METAL"
            scene.cycles.device = "GPU"
    except (TypeError, RuntimeError):
        pass
    scene.render.resolution_x = RENDER_WIDTH
    scene.render.resolution_y = RENDER_HEIGHT
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    return scene, liquid, mat


def render(cache, samples):
    scene, liquid, mat = build_scene()
    scene.cycles.samples = samples
    axis_value = mat.node_tree.nodes["Jet axis"].inputs[1]
    levels = {
        frame: pool_level(*read_surface(cache, frame)[:2])
        for frame in range(WARMUP, FRAMES)
    }
    # A fixed camera keeps the jet steady under the cable. Place the median pool level
    # on the waterline row.
    camera = scene.camera
    up = camera.rotation_euler.to_matrix() @ Vector((0, 1, 0))
    drop = (0.5 - WATERLINE / RENDER_HEIGHT) * ORTHO_SCALE * RENDER_HEIGHT / RENDER_WIDTH
    camera.location = Vector((0, 0, float(np.median(list(levels.values()))) - drop / up.z)) + CAMERA_OFFSET
    # Only the jet and splash reach the page, so render the band around them.
    scene.render.use_border = True
    scene.render.border_min_x, scene.render.border_max_x = 0.28, 0.72
    scene.render.border_min_y, scene.render.border_max_y = 1 - WATERLINE / RENDER_HEIGHT - 0.02, 1
    for frame in range(WARMUP, FRAMES):
        points, normals, triangles = read_surface(cache, frame)
        axis = jet_axis(points, levels[frame])
        rise = points[:, 2] - levels[frame]
        points = lower_crown(points, axis)
        mesh = bpy.data.meshes.new(f"Reconstructed liquid interface {frame}")
        mesh.vertices.add(len(points))
        mesh.vertices.foreach_set("co", points.ravel())
        mesh.loops.add(triangles.size)
        mesh.loops.foreach_set("vertex_index", triangles.ravel())
        mesh.polygons.add(len(triangles))
        mesh.polygons.foreach_set(
            "loop_start", np.arange(0, triangles.size, 3, dtype=np.int32)
        )
        mesh.polygons.foreach_set("use_smooth", np.ones(len(triangles), dtype=bool))
        mesh.update(calc_edges=True)
        mesh.attributes.new("Rise", "FLOAT", "POINT").data.foreach_set("value", rise)
        mesh.materials.append(mat)
        previous = liquid.data
        liquid.data = mesh
        bpy.data.meshes.remove(previous)
        axis_value.default_value = axis

        scene.render.image_settings.media_type = "MULTI_LAYER_IMAGE"
        scene.render.image_settings.use_exr_interleave = True
        scene.render.image_settings.color_depth = "32"
        scene.render.filepath = str((cache / "exr" / f"pour-{frame:04d}.exr").resolve())
        bpy.ops.render.render(write_still=True)
        print(f"Rendered frame {frame}, pool level {levels[frame]:.4f}", flush=True)


def composite(cache):
    """Cut the jet and splash out of each rendered frame at half size.

    Returns the area of splash beside the jet just above the waterline in each frame.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.view_settings.view_transform = "AgX"
    settings = scene.render.image_settings
    settings.media_type = "IMAGE"
    settings.file_format = "PNG"
    settings.color_mode = "RGBA"
    settings.color_depth = "16"
    frames = cache / "frames"
    frames.mkdir(exist_ok=True)
    base = slice(WATERLINE - SPLASH_BASE, WATERLINE)
    beside = np.abs(np.arange(RENDER_WIDTH // 2) + 0.5 - RENDER_WIDTH // 4) > 12
    areas = []
    for frame in range(WARMUP, FRAMES):
        inp = oiio.ImageInput.open(str(cache / "exr" / f"pour-{frame:04d}.exr"))
        channels = list(inp.spec().channelnames)
        pixels = inp.read_image(format=oiio.FLOAT)
        inp.close()

        def channel(name):
            return pixels[:, :, next(i for i, c in enumerate(channels) if name in c)]

        alpha = channel("Combined.A")
        splash = channel("Splash")
        rendered = splash.copy()
        # Measure the splash as rendered, so filling below it leaves the loop's start alone.
        rows = splash[WATERLINE - 48 : WATERLINE].reshape(24, 2, RENDER_WIDTH // 2, 2)
        areas.append(float(rows.mean(axis=(1, 3))[:, beside].sum()))
        # The splash pass fades the crown out just above the pool and leaves out the
        # crater inside it, which let the cobalt show between the splash and the pool.
        # Below the jet and crown, keep what the camera sees down to the waterline. The
        # crown widens by a pixel every other row on the way down, so it flares into
        # the pool instead of ending in a wall. The faint outer ring would leave a haze,
        # so it stays as rendered.
        def solid(coverage):
            t = np.clip((coverage[base] - 0.3) / 0.4, 0, 1)
            return t * t * (3 - 2 * t)

        fill = np.maximum.accumulate(solid(splash), axis=0)
        crown = solid(channel("Crown"))
        flare = crown[0]
        for row in range(SPLASH_BASE):
            if row % 2:
                flare = np.maximum(flare, np.maximum(np.roll(flare, 1), np.roll(flare, -1)))
            flare = np.maximum(flare, crown[row])
            fill[row] = np.maximum(fill[row], flare)
        splash[base] = np.maximum(splash[base], fill)
        # The AOV includes antialiased coverage, so scale the premultiplied beauty by it.
        weight = np.divide(splash, alpha, out=np.zeros_like(alpha), where=alpha > 1e-6)
        out = np.stack(
            [channel("Combined." + key) * weight for key in "RGB"] + [splash], axis=2
        )
        # Record how much of each pixel is jet and how much is crown in front of the
        # jet. Pixels filled in below the splash take the shares of the splash above.
        seen = rendered > 0.02
        shares = np.zeros((RENDER_HEIGHT, RENDER_WIDTH, 2), dtype=np.float32)
        for k, name in enumerate(["Jet", "Front"]):
            np.divide(channel(name), rendered, out=shares[:, :, k], where=seen)
        above = np.where(seen, np.arange(RENDER_HEIGHT)[:, None], 0)
        np.maximum.accumulate(above, axis=0, out=above)
        shares = np.take_along_axis(shares, np.repeat(above[:, :, None], 2, axis=2), axis=0)
        out = np.concatenate([out, np.clip(shares, 0, 1) * splash[:, :, None]], axis=2)
        # Below the waterline the pool hides the liquid.
        out[WATERLINE:] = 0
        out = out.reshape(RENDER_HEIGHT // 2, 2, RENDER_WIDTH // 2, 2, 6).mean(axis=(1, 3))
        np.save(frames / f"parts-{frame:04d}.npy", out[:, :, 4:].astype(np.float16))
        out = out[:, :, :4]
        flat = bpy.data.images.new(
            f"Pour frame {frame}",
            width=out.shape[1],
            height=out.shape[0],
            alpha=True,
            float_buffer=True,
        )
        flat.alpha_mode = "PREMUL"
        flat.pixels.foreach_set(np.ascontiguousarray(out[::-1]).ravel())
        flat.update()
        flat.save_render(str((frames / f"pour-{frame:04d}.png").resolve()), scene=scene)
        bpy.data.images.remove(flat)
    print(f"Cut out frames {WARMUP}-{FRAMES - 1}", flush=True)
    return areas


def read_png(path):
    image = oiio.ImageInput.open(str(path))
    pixels = image.read_image(format=oiio.FLOAT)
    image.close()
    pixels[:, :, :3] *= pixels[:, :, 3:]
    return pixels


def write_png(path, premultiplied):
    alpha = premultiplied[:, :, 3:]
    color = np.divide(
        premultiplied[:, :, :3],
        alpha,
        out=np.zeros_like(premultiplied[:, :, :3]),
        where=alpha > 1e-6,
    )
    straight = np.concatenate([color, alpha], axis=2)
    pixels = np.round(np.clip(straight, 0, 1) * 255).astype(np.uint8)
    spec = oiio.ImageSpec(pixels.shape[1], pixels.shape[0], 4, oiio.UINT8)
    image = oiio.ImageOutput.create(str(path))
    image.open(str(path), spec)
    image.write_image(pixels)
    image.close()


def jet_middle(frame, waterline, centre):
    """Column of the jet's midline just above the splash."""
    middles = []
    for row in frame[waterline - 45 : waterline - 35, :, 3]:
        if row[centre] < 0.5:
            raise ValueError("Expected the jet to cover the centre column above the splash.")
        left = right = centre
        while row[left - 1] >= 0.5:
            left -= 1
        while row[right + 1] >= 0.5:
            right += 1
        # Place each edge where the coverage crosses one half.
        left -= (row[left] - 0.5) / (row[left] - row[left - 1]) - 0.5
        right += (row[right] - 0.5) / (row[right] - row[right + 1]) - 0.5
        middles.append((left + right) / 2)
    return float(np.mean(middles))


def shift(frame, offset):
    """Move a frame right by a fraction of a column."""
    whole = math.floor(offset)
    part = offset - whole
    return (1 - part) * np.roll(frame, whole, axis=1) + part * np.roll(frame, whole + 1, axis=1)


def layer_crowns(loop, parts, waterline, centre):
    """Add the splash from later in the loop to each frame.

    Each copy leaves out its own jet. Its crown in front of the jet passes in front
    of this frame's jet and splash, and the rest of it goes behind them.
    """
    height = loop[0].shape[0]
    # Copy the rows around the splash and move each copy under this frame's jet,
    # so the copies meet the jet wherever it sways.
    rise = np.clip((np.arange(height) - (waterline - 50)) / 10, 0, 1)[:, None, None]
    middles = [jet_middle(frame, waterline, centre) for frame in loop]
    step = LOOP // CROWNS
    layered = []
    for i, frame in enumerate(loop):
        frame = frame.copy()
        for k in range(1, CROWNS):
            j = (i + k * step) % LOOP
            copy = rise * shift(loop[j], middles[i] - middles[j])
            jet, ahead = np.moveaxis(rise * shift(parts[j], middles[i] - middles[j]), 2, 0)
            alpha = copy[:, :, 3]
            visible = alpha > 1e-4
            jet = np.clip(np.divide(jet, alpha, out=np.zeros_like(alpha), where=visible), 0, 1)
            ahead = np.clip(np.divide(ahead, alpha, out=np.zeros_like(alpha), where=visible), 0, 1 - jet)
            front = copy * ahead[:, :, None]
            behind = copy * (1 - jet - ahead)[:, :, None]
            # The front and back of a copy cover different parts of a pixel, so add
            # them around this frame rather than compositing one over the other.
            frame = front + frame * (1 - front[:, :, 3:]) + behind * (1 - frame[:, :, 3:])
        layered.append(frame)
    print(f"Layered {CROWNS} splashes per loop; jet midline {min(middles):.1f}-{max(middles):.1f}")
    return layered


def assemble(cache, areas, loop_output, still_output, quality):
    rendered = [
        read_png(cache / "frames" / f"pour-{frame:04d}.png")
        for frame in range(WARMUP, FRAMES)
    ]
    # Premultiplied coverage of the jet and of the crown in front of it.
    shares = [
        np.load(cache / "frames" / f"parts-{frame:04d}.npy").astype(np.float32)
        for frame in range(WARMUP, FRAMES)
    ]
    loop = []
    parts = []
    splash = []
    for i in range(LOOP):
        frame = rendered[i]
        part = shares[i]
        area = areas[i]
        if i < FADE:
            weight = (i + 1) / (FADE + 1)
            frame = weight * frame + (1 - weight) * rendered[LOOP + i]
            part = weight * part + (1 - weight) * shares[LOOP + i]
            area = weight * area + (1 - weight) * areas[LOOP + i]
        loop.append(frame)
        parts.append(part)
        splash.append(area)

    # Start the loop as a surge lands, when the splash beside the jet grows fastest.
    height, width = loop[0].shape[:2]
    waterline = WATERLINE // 2
    centre = width // 2
    splash = np.array(splash)
    growth = np.roll(splash, -1) - np.roll(splash, 1)
    start = int(np.argmax(growth))
    loop = loop[start:] + loop[:start]
    parts = parts[start:] + parts[:start]
    print(f"Splash area by frame: {np.round(splash).astype(int).tolist()}; start {start}")
    loop = layer_crowns(loop, parts, waterline, centre)

    coverage = np.max([f[:, :, 3] for f in loop], axis=0)
    xs = np.nonzero(coverage.max(axis=0) > 1 / 255)[0]
    half = CELL_WIDTH // 2
    reach = max(centre - xs.min(), xs.max() + 1 - centre)
    if reach > half:
        print(f"Warning: liquid reaches {reach} px from the jet; cells keep {half}")
    crop = slice(centre - half, centre + half)
    cells = [f[:waterline, crop] for f in loop]
    cell_height, cell_width = cells[0].shape[:2]
    rows = math.ceil(LOOP / COLUMNS)
    atlas = np.zeros((rows * cell_height, COLUMNS * cell_width, 4), dtype=np.float32)
    for i, cell in enumerate(cells):
        row, column = divmod(i, COLUMNS)
        atlas[
            row * cell_height : (row + 1) * cell_height,
            column * cell_width : (column + 1) * cell_width,
        ] = cell
    for pixels, output in [(atlas, loop_output), (cells[0], still_output)]:
        png = cache / (output.stem + ".png")
        write_png(png, pixels)
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["cwebp", "-quiet", "-q", str(quality), "-alpha_q", "100", "-m", "6",
             "-sharp_yuv", str(png), "-o", str(output)],
            check=True,
        )
    print(
        f"Cells {cell_width} x {cell_height} in {COLUMNS} columns; "
        f"render columns {centre - half}-{centre + half} of {width}, rows 0-{waterline}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loop-output", type=Path, default=PROJECT / "public/art/cover-pour-loop.webp")
    parser.add_argument("--still-output", type=Path, default=PROJECT / "public/art/cover-pour.webp")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--reuse-cache", action="store_true")
    parser.add_argument("--reuse-frames", action="store_true")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--quality", type=int, default=86)
    args = parser.parse_args(
        sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    )
    if (args.reuse_cache or args.reuse_frames) and not args.cache:
        parser.error("--reuse-cache and --reuse-frames require an existing --cache")
    with TemporaryDirectory(prefix="syphon-cover-pour-") as scratch:
        cache = (args.cache or Path(scratch)).resolve()
        cache.mkdir(parents=True, exist_ok=True)
        if not (args.reuse_cache or args.reuse_frames):
            bake(cache)
        if not args.reuse_frames:
            render(cache, args.samples)
        areas = composite(cache)
        assemble(cache, areas, args.loop_output, args.still_output, args.quality)


if __name__ == "__main__":
    main()
