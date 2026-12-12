"""Bake and render the looping amber pour on the Syphon cover in Blender 5.3.

    blender -b -t 8 --python-exit-code 1 -P scripts/render-cover-pour.py

The FLIP bake supplies the falling jet and the surface displaced by its impact.
The rendered foot and the canvas waterline share outgoing waves sampled from
that surface. pngquant and cwebp encode one atlas and its first frame.

Use -- --cache /tmp/syphon-cover-pour to retain the bake and rendered passes.
Add --reuse-cache to change the geometry or material without baking again, or
--reuse-frames to re-encode the atlas and still from these renders.
"""

import argparse
import gzip
import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np
import OpenImageIO as oiio
import PyOpenColorIO as ocio
from mathutils import Vector
from mathutils.bvhtree import BVHTree

PROJECT = Path(__file__).resolve().parents[1]
DOMAIN = (2.4, 1.4, 1.44)
DOMAIN_CENTER_Z = 0.72
# A deep pool absorbs the jet. Shallow pools rebound off the floor and slosh.
POOL_DEPTH = 0.45
# Outflow strips at the walls skim wave crests and the jet's added volume.
WEIR = 0.035
SIM_FPS = 48
# Two swells pass the impact over a 2.5-second loop.
BAKE_PERIOD = 36
LOOP = 60
FADE = 8
# The jet lands near frame 13 and settles before the tank's reflections return.
WARMUP = 28
FRAMES = WARMUP + BAKE_PERIOD + FADE
# Each arriving pulse displaces a sheet of liquid away from the impact.
SURGES = 2
FPS = 24
RENDER_WIDTH, RENDER_HEIGHT = 960, 480
ORTHO_SCALE = 1.84
WATERLINE = 350
CELL_WIDTH, CELL_HEIGHT = 320, 390
WORLD_WIDTH = ORTHO_SCALE * CELL_WIDTH / RENDER_WIDTH
POOL_RADII = np.linspace(0.07, 0.25, 37)
LAUNCH_RADIUS = 0.115
COLUMNS = 10
GUTTER = 3  # Extra top/bottom texels keep adjacent cells out of the browser's filter.
POOL_RGB = np.array([247, 152, 54], dtype=np.float32) / 255
ANGLES = np.linspace(0, math.tau, 96, endpoint=False)
# Sample from just above the spout down to the start of the spreading sheet.
JET_HEIGHTS = np.linspace(0.70, 0.155, 80)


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
        fs.velocity_coord = inflow((frame - WARMUP) / BAKE_PERIOD)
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


def jet_sections(points, triangles, frame):
    """Intersect the baked stream with horizontal planes and sample each contour."""
    # The falling column encloses the origin throughout the visible part of the bake.
    keep = (points[:, 2] > JET_HEIGHTS[-1] - 0.03) & (np.hypot(points[:, 0], points[:, 1]) < 0.13)
    triangles = triangles[keep[triangles].all(axis=1)]
    edges = np.vstack((triangles[:, :2], triangles[:, 1:], triangles[:, [2, 0]]))
    start, end = points[edges[:, 0]], points[edges[:, 1]]
    sections = []
    for height in JET_HEIGHTS:
        crossed = (start[:, 2] > height) != (end[:, 2] > height)
        a, b = start[crossed], end[crossed]
        if len(a) < 3:
            raise ValueError(f"Missing jet cross-section at height {height:.3f} in frame {frame}")
        fraction = (height - a[:, 2]) / (b[:, 2] - a[:, 2])
        x, y = (a[:, :2] + fraction[:, None] * (b[:, :2] - a[:, :2])).T
        sections.append(np.interp(ANGLES, np.arctan2(y, x), np.hypot(x, y), period=math.tau))
    return np.array(sections)


def smoothstep(start, end, value):
    t = np.clip((value - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def sample_bake(cache, frame):
    points, normals, triangles = read_surface(cache, frame)
    points[:, 2] -= pool_level(points, normals)
    jet = jet_sections(points, triangles, frame)
    # Take the upper interface along each ray. A folded lip can intersect it
    # more than once. The lower boundary of the tank lies outside this slice.
    near = (np.hypot(points[:, 0], points[:, 1]) < 0.29) & (np.abs(points[:, 2]) < 0.18)
    local = triangles[near[triangles].all(axis=1)]
    ids, indices = np.unique(local, return_inverse=True)
    tree = BVHTree.FromPolygons(points[ids].tolist(), indices.reshape(-1, 3).tolist(), all_triangles=True)
    pool = np.empty((len(POOL_RADII), len(ANGLES)))
    for row, r in enumerate(POOL_RADII):
        for col, angle in enumerate(ANGLES):
            hit, _, _, _ = tree.ray_cast((r * math.cos(angle), r * math.sin(angle), 0.18), (0, 0, -1), 0.36)
            if hit is None:
                raise ValueError(f"Missing liquid surface in frame {frame} at radius {r}, angle {angle}")
            pool[row, col] = hit.z
    # Remove particle-scale bumps while retaining the propagating crown and the
    # depression it leaves behind. Angles wrap around the jet.
    for _ in range(3):
        pool = (np.roll(pool, -1, 1) + 2 * pool + np.roll(pool, 1, 1)) / 4
    pad = np.pad(pool, ((2, 2), (0, 0)), mode="edge")
    pool = (pad[:-4] + 4 * pad[1:-3] + 6 * pad[2:-2] + 4 * pad[3:-1] + pad[4:]) / 16
    return np.vstack((jet, pool))


def loop_surfaces(cache):
    samples = np.array([sample_bake(cache, f) for f in range(WARMUP, FRAMES)])
    weight = smoothstep(0, FADE + 1, np.arange(1, FADE + 1))[:, None, None]
    samples[:FADE] = weight * samples[:FADE] + (1 - weight) * samples[BAKE_PERIOD:BAKE_PERIOD + FADE]
    poses = []
    for i in range(LOOP):
        phase = math.tau * i / LOOP
        # Keep the incoming jet and the rebounding pool on the same clock.
        # Vary the arrival spacing and viewing azimuth slightly over the loop.
        t = (14 + SURGES * BAKE_PERIOD * i / LOOP + 1.6 * np.sin(phase)) % BAKE_PERIOD
        a = int(t)
        pose = samples[a] + (t - a) * (samples[(a + 1) % BAKE_PERIOD] - samples[a])
        turn = 2.5 * np.sin(phase + 0.3)
        k = math.floor(turn)
        poses.append(np.roll(pose, k, 1) * (1 - (turn - k)) + np.roll(pose, k + 1, 1) * (turn - k))
    poses = np.array(poses)
    poses = (np.roll(poses, 1, 0) + 2 * poses + np.roll(poses, -1, 0)) / 4
    # Let the broader pool respond over several frames while fine reflections
    # continue to flow down the stream. Wrap the filter across the loop.
    pool = poses[:, len(JET_HEIGHTS):]
    offsets = np.arange(-7, 8)
    weights = np.exp(-0.5 * (offsets / 2.6) ** 2)
    pool[:] = sum(w * np.roll(pool, offset, axis=0) for w, offset in zip(weights / weights.sum(), offsets))
    return poses


def outgoing_waves(poses):
    # Follow the displaced fluid on either side of the stream. Each station
    # receives the same elevation later. Radial spreading and viscous losses
    # attenuate it as it travels away from the impact.
    ring = poses[:, len(JET_HEIGHTS) + np.argmin(abs(POOL_RADII - LAUNCH_RADIUS))]
    signals = []
    for side in (len(ANGLES) // 2, 0):
        sector = np.take(ring, side + np.arange(-7, 8), axis=1, mode="wrap").mean(axis=1)
        signal = 0.8 * sector + 0.2 * ring.mean(axis=1)
        signals.append(np.rint((signal - signal.mean()) / WORLD_WIDTH * 4096).astype(int))

    step = 1 / 16
    x = np.arange(73) * step * WORLD_WIDTH
    # The surface turns from a slow hydraulic rebound into a wider gravity wave.
    distance = np.maximum(0, x - 0.135)
    delay = FPS * (distance / 0.72 + 0.08 * (1 - np.exp(-distance / 0.10)))
    damping = np.exp(-distance / 1.9) / np.sqrt(1 + distance / 0.72)
    gain = 0.84 * damping * (1 - smoothstep(1.45, x[-1], x))
    # The shaded center covers the lower shelf. The outer part of the mesh
    # shares the canvas contour, including its negative displacements.
    reveal = smoothstep(0.135, 0.26, x)
    stations = np.column_stack((np.round(delay, 4), np.round(gain * reveal, 5),
                                np.rint(-0.061 / WORLD_WIDTH * 4096 * (1 - reveal))))
    data = {"step": step, "left": signals[0].tolist(), "right": signals[1].tolist(), "stations": stations.tolist()}
    # Use the exported (quantized) values in the render as well.
    t = np.arange(LOOP)[:, None] - stations[:, 0]
    left = np.floor(t).astype(int)
    mix = t - left
    # The visible 3D sheet uses the full wave. Keep the canvas tucked behind
    # it until their crests have the same height and tangent.
    profiles = np.array([
        ((1 - mix) * side[left % LOOP] + mix * side[(left + 1) % LOOP]) * np.round(gain, 5)
        for side in signals
    ]) * WORLD_WIDTH / 4096
    return data, x, profiles


def wave_height(distance, spacing, profile):
    # Cubic Hermite interpolation through the stations, matching the tangents
    # of the canvas Béziers. This part of the mesh is well inside the last one.
    position = distance / spacing
    i = np.floor(position).astype(int)
    t = position - i
    a, b = profile[i], profile[i + 1]
    m = (b - profile[np.maximum(i - 1, 0)]) / 2
    n = (profile[i + 2] - a) / 2
    return a + t * (m + t * (3 * (b - a) - 2 * m - n + t * (2 * (a - b) + m + n)))


def pour_geometry(pose, distances, waves):
    jet = pose[:len(JET_HEIGHTS)]
    jet = (np.roll(jet, 1, axis=1) + 2 * jet + np.roll(jet, -1, axis=1)) / 4
    pool = pose[len(jet):]
    # A shallow slice through the basin exposes the depression around the jet.
    # Extend it past the artwork's sides, where the two waterlines coincide.
    end = np.minimum(0.34 / np.maximum(abs(np.cos(ANGLES)), 0.001),
                     0.087 / np.maximum(abs(np.sin(ANGLES)), 0.001))
    radial = np.linspace(0, 1, 86)[1:, None] ** 2
    radius = jet[-1] + radial * (end - jet[-1])
    travel = radius - jet[-1]
    sample_r = np.clip(0.062 + (radius - 0.062) / 1.42, POOL_RADII[0], POOL_RADII[-1])
    pool_height = np.column_stack([np.interp(sample_r[:, j], POOL_RADII, pool[:, j]) for j in range(len(ANGLES))])
    collar = JET_HEIGHTS[-1] * np.maximum(0, 1 - np.sqrt(travel / 0.113)) ** 2
    height = collar + 0.057 * np.tanh(pool_height / 0.098) * smoothstep(0, 0.058, travel)
    x = radius * np.cos(ANGLES)
    outer = np.where(x < 0, wave_height(abs(x), distances[1], waves[0]), wave_height(abs(x), distances[1], waves[1]))
    height += smoothstep(0.132, 0.212, abs(x)) * (outer - height)
    # Submerge the matte edge by one source texel across the overlap. A shared
    # contour would otherwise accumulate antialiasing from both surfaces.
    height -= 0.004 * smoothstep(0.218, 0.269, abs(x))
    radii = np.vstack((jet, radius))
    heights = np.vstack((np.broadcast_to(JET_HEIGHTS[:, None], jet.shape), height))
    # Soften the reflection as the stream fans out across the surface.
    foot = 0.16 * np.exp(-((JET_HEIGHTS - JET_HEIGHTS[-1]) / 0.07) ** 2)
    spread = np.vstack((np.broadcast_to(foot[:, None], jet.shape), 0.16 + 0.84 * smoothstep(0, 0.12, travel)))
    vertices = np.stack((radii * np.cos(ANGLES), radii * np.sin(ANGLES), heights), axis=2)
    # Close the slice below the lowest trough and ease its front face into amber.
    for depth in (0.008, 0.025, 0.13):
        face = vertices[len(radii) - 1:len(radii)].copy()
        face[:, :, 2] -= depth
        vertices = np.concatenate((vertices, face))
        edge = spread[len(radii) - 1]
        spread = np.vstack((spread, edge + (1 - edge) * smoothstep(0, 0.03, depth)))
    return vertices.reshape(-1, 3), spread.ravel()


def surface_mesh(vertices, spread, material):
    # Each ring shares vertices with its neighbors. The hidden end caps keep
    # transmission rays inside a closed volume at the spout and pool.
    n = len(ANGLES)
    ring = np.arange(len(vertices) - n).reshape(-1, n)
    adjacent = np.roll(ring, -1, axis=1)
    sides = np.stack((ring, ring + n, adjacent + n, adjacent), axis=2).reshape(-1, 4)
    faces = sides.tolist() + [list(range(n)), list(range(len(vertices) - 1, len(vertices) - n - 1, -1))]
    mesh = bpy.data.meshes.new("Continuous jet and spreading foot")
    mesh.from_pydata(vertices.tolist(), [], faces)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), dtype=bool))
    mesh.attributes.new("Spread", "FLOAT", "POINT").data.foreach_set("value", spread.astype(np.float32))
    mesh.materials.append(material)
    return mesh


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
    water.inputs["IOR"].default_value = 1.345
    spread = node("ShaderNodeAttribute")
    spread.attribute_name = "Spread"

    def along_sheet(lo, hi, at_jet, at_pool):
        ramp = node("ShaderNodeMapRange")
        ramp.interpolation_type = "SMOOTHERSTEP"
        ramp.inputs["From Min"].default_value = lo
        ramp.inputs["From Max"].default_value = hi
        ramp.inputs["To Min"].default_value = at_jet
        ramp.inputs["To Max"].default_value = at_pool
        link(spread.outputs["Fac"], ramp.inputs[0])
        return ramp.outputs[0]

    link(along_sheet(0, 0.73, 0.065, 0.36), water.inputs["Roughness"])
    link(along_sheet(0, 0.66, 0.92, 0.15), water.inputs["Transmission Weight"])
    # The pool is an exact display-space color. Carry the surface coordinate
    # through the render so the outer edge can meet CSS after tone mapping.
    pool = scene.view_layers[0].aovs.add()
    pool.name = "Pool"
    pool.type = "VALUE"
    mask = node("ShaderNodeOutputAOV")
    mask.aov_name = pool.name
    link(along_sheet(0.13, 0.98, 0, 1), mask.inputs["Value"])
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
    scene.camera.location = (0, -5, 0)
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
    # Keep the nozzle and the still-water datum on their original scanlines.
    metres_per_pixel = ORTHO_SCALE / RENDER_WIDTH
    scene.camera.location.z = (WATERLINE - RENDER_HEIGHT / 2) * metres_per_pixel
    scene.render.use_border = True
    scene.render.border_min_x = (RENDER_WIDTH - CELL_WIDTH) / (2 * RENDER_WIDTH) - 0.01
    scene.render.border_max_x = 1 - scene.render.border_min_x
    scene.render.border_min_y, scene.render.border_max_y = 1 - CELL_HEIGHT / RENDER_HEIGHT - 0.02, 1
    scene.render.image_settings.media_type = "MULTI_LAYER_IMAGE"
    scene.render.image_settings.use_exr_interleave = True
    scene.render.image_settings.color_depth = "32"
    poses = loop_surfaces(cache)
    data, distances, waves = outgoing_waves(poses)
    for i, pose in enumerate(poses):
        vertices, spread = pour_geometry(pose, distances, waves[:, i])
        previous = liquid.data
        liquid.data = surface_mesh(vertices, spread, mat)
        bpy.data.meshes.remove(previous)
        scene.render.filepath = str(cache / "exr" / f"surface-{i:02d}.exr")
        bpy.ops.render.render(write_still=True)
    (cache / "waterline.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


def read_cells(cache):
    # Use Blender's display transform on the studio reflections, then blend the
    # gently sloping perimeter into the same sRGB orange as the page.
    color_dir = Path(bpy.utils.system_resource("DATAFILES", path="colormanagement"))
    config = ocio.Config.CreateFromFile(str(color_dir / "config.ocio"))
    display = ocio.DisplayViewTransform(src=ocio.ROLE_SCENE_LINEAR, display="sRGB", view="AgX")
    agx = config.getProcessor(display).getDefaultCPUProcessor()
    left = (RENDER_WIDTH - CELL_WIDTH) // 2
    cells = []
    for i in range(LOOP):
        image = oiio.ImageInput.open(str(cache / "exr" / f"surface-{i:02d}.exr"))
        names = image.spec().channelnames
        pixels = image.read_image(format=oiio.FLOAT)[:CELL_HEIGHT, left:left + CELL_WIDTH]
        image.close()
        beauty = pixels[:, :, [names.index(f"ViewLayer.Combined.{c}") for c in "RGBA"]]
        alpha = beauty[:, :, 3:]
        color = np.zeros_like(beauty[:, :, :3], order="C")
        np.divide(beauty[:, :, :3], alpha, out=color, where=alpha > 1e-6)
        agx.applyRGB(color)
        cover = pixels[:, :, names.index("ViewLayer.Pool.X")][..., None]
        pool = np.clip(np.divide(cover, alpha, out=np.zeros_like(alpha), where=alpha > 1e-6), 0, 1)
        row, col = np.ogrid[:CELL_HEIGHT, :CELL_WIDTH]
        depth = (row - WATERLINE) * ORTHO_SCALE / RENDER_WIDTH
        across = abs((col + 0.5) / CELL_WIDTH - 0.5)
        pool = np.maximum(pool, smoothstep(0.016, 0.049, depth)[:, :, None])
        color += pool * (POOL_RGB - color)
        alpha = alpha * (1 - smoothstep(0.39, 0.47, across)[:, :, None])
        cells.append(oiio.ImageBuf(np.ascontiguousarray(np.concatenate((color * alpha, alpha), axis=2))))
    return cells


def write_png(path, pixels):
    spec = oiio.ImageSpec(pixels.shape[1], pixels.shape[0], 4, oiio.UINT8)
    spec.attribute("oiio:UnassociatedAlpha", 1)
    image = oiio.ImageOutput.create(str(path))
    image.open(str(path), spec)
    image.write_image(pixels)
    image.close()


def encode_atlas(cache, cells, output, still_output, quality):
    width = 160  # Covers the widest layout at 2×.
    height = width * CELL_HEIGHT // CELL_WIDTH
    rows = math.ceil(LOOP / COLUMNS)
    pitch = height + 2 * GUTTER
    atlas = np.zeros((rows * pitch, COLUMNS * width, 4), dtype=np.uint8)
    target = oiio.ImageBuf(oiio.ImageSpec(width, height, 4, oiio.FLOAT))
    for i, cell in enumerate(cells):
        # Filter each frame independently, with its alpha associated, to keep
        # the waterline and spout clean when the art is reduced to display size.
        if not oiio.ImageBufAlgo.resize(target, cell, filtername="lanczos3"):
            raise RuntimeError(target.geterror())
        pixels = target.get_pixels()
        alpha = pixels[:, :, 3:]
        np.divide(pixels[:, :, :3], alpha, out=pixels[:, :, :3], where=alpha > 1e-6)
        row, col = divmod(i, COLUMNS)
        top, left = row * pitch, col * width
        padded = np.pad(pixels, ((GUTTER, GUTTER), (0, 0), (0, 0)), mode="edge")
        atlas[top:top + pitch, left:left + width] = np.rint(255 * np.clip(padded, 0, 1))

    # Share a palette across the loop so the amber shading is stable in motion.
    png = cache / f"atlas-{width}.png"
    palette = cache / f"palette-{width}.png"
    write_png(png, atlas)
    subprocess.run(["pngquant", "--nofs", "--force", "--output", str(palette), "72", "--", str(png)], check=True)
    config = oiio.ImageSpec()
    config.attribute("oiio:UnassociatedAlpha", 1)
    source = oiio.ImageInput.open(str(palette), config)
    indexed = source.read_image(format=oiio.UINT8)
    source.close()
    orange = np.rint(255 * POOL_RGB).astype(np.int16)
    # Resampling can move a flat perimeter pixel by one or two sRGB levels.
    solid = atlas[:, :, 3] == 255
    indexed[solid, 3] = 255
    flat_pool = (atlas[:, :, 3] > 0) & np.all(np.abs(atlas[:, :, :3] - orange) <= 2, axis=2)
    indexed[flat_pool, :3] = orange
    indexed[indexed[:, :, 3] == 0] = 0
    for pixels, path in [(indexed, output), (indexed[GUTTER:GUTTER + height, :width], still_output)]:
        write_png(png, pixels)
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cwebp", "-quiet", "-lossless", "-exact", "-q", str(quality),
                        "-m", "6", str(png), "-o", str(path)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loop-output", type=Path, default=PROJECT / "public/art/cover-pour-loop.webp")
    parser.add_argument("--still-output", type=Path, default=PROJECT / "public/art/cover-pour.webp")
    parser.add_argument("--waterline-output", type=Path, default=PROJECT / "shared/cover-waterline.json")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--reuse-cache", action="store_true")
    parser.add_argument("--reuse-frames", action="store_true")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--quality", type=int, default=100, help="Lossless WebP compression effort (0–100)")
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
        cells = read_cells(cache)
        metadata = cache / "waterline.json"
        if not metadata.is_file():
            raise ValueError("These frames need their matching waterline.json. Render once with --reuse-cache.")
        # Publish matching artwork and wave samples only after encoding succeeds.
        atlas, still = Path(scratch) / "loop.webp", Path(scratch) / "still.webp"
        encode_atlas(cache, cells, atlas, still, args.quality)
        for src, dest in [(atlas, args.loop_output), (still, args.still_output), (metadata, args.waterline_output)]:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)


if __name__ == "__main__":
    main()
