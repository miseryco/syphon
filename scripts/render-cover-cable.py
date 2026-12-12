"""Render the cable from the Syphon MIDI Device scene with Blender and cwebp.

    blender -b --factory-startup --python-exit-code 1 -P scripts/render-cover-cable.py

Optional arguments after -- include --artwork, --output, --width and --samples.
"""

import argparse
import math
import runpy
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector


site = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--artwork', type=Path, default=site.parent / 'sample-syphon/artwork')
parser.add_argument('--output', type=Path, default=site / 'public/art/cover-cable.webp')
parser.add_argument('--width', type=int, default=900)
parser.add_argument('--samples', type=int, default=100)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])

bpy.ops.wm.open_mainfile(filepath=str(args.artwork / 'workflow-animated/MIDI-Device-Loop.blend'))
scene = bpy.context.scene
camera = scene.camera
rotation = camera.rotation_euler.to_quaternion()
right, up, toward_viewer = [rotation @ Vector(axis) for axis in [(1, 0, 0), (0, 1, 0), (0, 0, 1)]]
height = 11.15
width = height * .75
left, top = -5.60, 3.72


def point(x, y, depth):
    """Convert normalized top-left image coordinates and studio depth to world space."""
    return (left + x * width) * right + (top - y * height) * up + depth * toward_viewer


def cubic(path, first_handle, second_handle, end, steps=72):
    start = path[-1]
    for i in range(1, steps + 1):
        t = i / steps
        s = 1 - t
        path.append(s**3 * start + 3*s*s*t * first_handle + 3*s*t*t * second_handle + t**3 * end)


# The source mesh has one ring per station and a single n-gon at either end.
# Preserve the original connector and coil until just before the terminal crosses it.
core = scene.objects['Cable | separate amber core']
glass = scene.objects['Cable | constant-diameter glass wall']
sides = core.data.polygons[-1].loop_total
vertices = core.data.vertices
centers = [(vertices[i].co + vertices[i+sides//2].co) / 2
           for i in range(0, len(vertices), sides)]
# Start the return bend early enough for the rear tube to clear the front
# strand and carry its studio highlight smoothly through the crossing.
splice = 865
path = centers[:splice+1]
direction = (centers[splice+1] - centers[splice-1]).normalized()
cubic(path, path[-1] + 1.055 * direction, point(.222, .3865, -.834), point(.220, .490, -.20))
cubic(path, point(.220, .640, .715), point(.500, .675, .52), point(.632, .715, .63))
cubic(path, point(.700, .736, .687), point(.700, .776, .811), point(.700, .800, .88))
lip = point(.700, .835, 1.16)
cubic(path, point(.700, .814, .92), point(.700, .824, 1.06), lip, 36)

# Lift the foreground coil through the crossing without changing its screen
# position. The sixth-degree bump eases both slope and curvature at each end.
for i in range(130, 221):
    offset = (i - 175) / 45
    path[i] = path[i] + .15 * (1 - offset**2)**3 * toward_viewer

# Parallel transport keeps a circular cross section through the long, twisting sweep.
frames = []
normal = (vertices[0].co - path[0]).normalized()
for i, center in enumerate(path):
    tangent = (path[min(i+1, len(path)-1)] - path[max(i-1, 0)]).normalized()
    normal = (normal - tangent * normal.dot(tangent)).normalized()
    frames.append((normal, tangent.cross(normal)))
rim_axis = (path[-1] - path[-2]).normalized()
circle = [(math.cos(math.tau * j / sides), math.sin(math.tau * j / sides)) for j in range(sides)]
to_end = [0.] * len(path)
for i in range(len(path)-2, -1, -1):
    to_end[i] = to_end[i+1] + (path[i+1] - path[i]).length


def mesh_from_rings(obj, rings, hollow):
    vertices = []
    for center, frame, radius in rings:
        n, side = frame
        vertices.extend(center + radius * (a*n + b*side) for a, b in circle)
    faces = [(i*sides+j, i*sides+(j+1)%sides, (i+1)*sides+(j+1)%sides, (i+1)*sides+j)
             for i in range(len(rings)-1) for j in range(sides)]
    last = (len(rings)-1) * sides
    if hollow:
        faces.extend((last+j, last+(j+1)%sides, (j+1)%sides, j) for j in range(sides))
    else:
        faces.extend((tuple(reversed(range(sides))), tuple(last+j for j in range(sides))))
    original = obj.data
    mesh = bpy.data.meshes.new(obj.name + ' | extended to cover')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for material in original.materials:
        mesh.materials.append(material)
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    obj.data = mesh
    bpy.data.meshes.remove(original)


# Slightly thicken and fire-polish the cut edge. The glass doubles back down the
# actual bore, so the mouth can show both a reflection and a visible inner wall.
outer = .205
bore = .190
lip_outer = .223
lip_bore = .186
wall_rings = []
for center, frame, distance in zip(path, frames, to_end):
    flare = max(0., 1 - distance / .19)
    flare = flare**2 * (3 - 2*flare)
    wall_rings.append((center, frame, outer + (lip_outer-outer)*flare))
radius = (lip_outer - lip_bore) / 2
for i in range(1, 11):
    angle = math.pi * i / 11
    wall_rings.append((lip + rim_axis*radius*math.sin(angle), frames[-1],
                       lip_outer - radius*(1-math.cos(angle))))
for center, frame, distance in reversed(list(zip(path, frames, to_end))):
    flare = max(0., 1 - distance / .19)
    flare = flare**2 * (3 - 2*flare)
    wall_rings.append((center, frame, bore + (lip_bore-bore)*flare))
mesh_from_rings(glass, wall_rings, hollow=True)
core_rings = [(center, frame, .189) for center, frame, distance in zip(path, frames, to_end) if distance > .055]
mesh_from_rings(core, core_rings, hollow=False)

# Reuse the website's swept liquid coordinates, including the approved collar
# highlights. The palette below is the MIDI edition of light_variants.py.
source = runpy.run_path(str(site / 'scripts/source_motion.py'))
source['prepare_source'](None)
amber = bpy.data.materials['Amber liquid | transmissive core']
nodes = amber.node_tree.nodes
absorption = next(node for node in nodes if node.type == 'VOLUME_ABSORPTION')
absorption.inputs['Color'].default_value = (1, .4, .03, 1)
absorption.inputs['Density'].default_value = 1
for stop, color in zip(nodes['Color Ramp'].color_ramp.elements,
                       [(.62,.15,.004), (.80,.22,.006), (.95,.33,.012)]):
    stop.color = (*color, 1)
glow = nodes['Map Range']
glow.inputs['To Min'].default_value, glow.inputs['To Max'].default_value = .1, .02
for name, color, metal, rough in [
    ('Graphite molded barrel', (.38,.38,.4), 1., .38),
    ('Satin nickel | softly brushed', (.33,.32,.31), None, None),
    ('Polished nickel | rolled lip', (.42,.4,.38), None, None),
    ('Socket interiors | deep black', (.10,.10,.11), .1, .4),
    ('Strain relief | soft black rubber', (.40,.41,.43), 0., .5),
    ('Recessed charcoal face', (.16,.165,.18), 0., .55),
]:
    bsdf = bpy.data.materials[name].node_tree.nodes['Principled BSDF'].inputs
    bsdf['Base Color'].default_value = (*color, 1)
    if metal is not None:
        bsdf['Metallic'].default_value = metal
        bsdf['Roughness'].default_value = rough

world = scene.world.node_tree
background = world.nodes['Background']
background.inputs['Color'].default_value = (.9, .9, .91, 1)
texcoords = world.nodes.new('ShaderNodeTexCoord')
xyz = world.nodes.new('ShaderNodeSeparateXYZ')
strength = world.nodes.new('ShaderNodeMapRange')
strength.inputs['From Min'].default_value = -1
strength.inputs['To Min'].default_value = .4
world.links.new(texcoords.outputs['Generated'], xyz.inputs[0])
world.links.new(xyz.outputs['Z'], strength.inputs['Value'])
world.links.new(strength.outputs['Result'], background.inputs['Strength'])

# Refracted rays see cobalt behind the whole coil, or the actual rear strand
# at the crossing. The camera still sees a transparent background.
bpy.ops.mesh.primitive_plane_add(size=20, location=point(.5, .5, -2.5))
card = bpy.context.object
card.name = 'Cover blue | refraction card'
card.rotation_euler = camera.rotation_euler
card.visible_camera = card.visible_diffuse = card.visible_glossy = False
card.visible_shadow = card.visible_volume_scatter = False
card_material = bpy.data.materials.new('Cover blue transmitted through empty glass')
card_material.use_nodes = True
nodes = card_material.node_tree.nodes
emission = nodes.new('ShaderNodeEmission')
emission.inputs['Color'].default_value = (.025, .038, .32, 1)
card_material.node_tree.links.new(emission.outputs[0], nodes['Material Output'].inputs['Surface'])
card.data.materials.append(card_material)

camera.location = point(.5, .5, 13)
camera.data.ortho_scale = height
scene.objects['Studio floor'].hide_render = True
scene.render.film_transparent = True
scene.cycles.film_transparent_glass = False
scene.render.resolution_x = args.width
scene.render.resolution_y = round(args.width / .75)
scene.render.resolution_percentage = 100
scene.cycles.samples = args.samples
scene.cycles.use_denoising = True
preferences = bpy.context.preferences.addons['cycles'].preferences
if 'METAL' in {item[0] for item in preferences.get_device_types(bpy.context)}:
    preferences.compute_device_type = 'METAL'
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == 'METAL'
    scene.cycles.device = 'GPU' if any(device.use for device in preferences.devices) else 'CPU'
else:
    scene.cycles.device = 'CPU'
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.frame_set(1)
with TemporaryDirectory(prefix='syphon-cover-cable-') as directory:
    scene.render.filepath = str(Path(directory) / 'cable.png')
    bpy.ops.render.render(write_still=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['cwebp', '-quiet', '-q', '91', '-m', '6', '-alpha_q', '100',
                    scene.render.filepath, '-o', str(args.output)], check=True)
