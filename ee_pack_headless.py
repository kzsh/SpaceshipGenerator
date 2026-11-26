#!/usr/bin/env python3
"""
Blender headless driver: generate a ship and export it as an EmptyEpsilon
model directory (OBJ + baked EE texture maps).

Run with:
    blender --background --python ee_pack_headless.py -- <seed> <ship_dir> [size] [ship_name]

<ship_dir> receives:
    <name>.obj            triangulated, UV-unwrapped
    <name>_color.png      diffuse albedo bake
    <name>_illumination.png   emission bake (engines; windows later)
    <name>_specular.png   flat specular level
    <name>_normal.png     tangent-space normal bake (hull detail + bevels)

Exit codes: 0 success, 1 any failure.
"""

import os
import sys
from math import radians

argv = sys.argv
try:
    sep = argv.index('--')
    script_args = argv[sep + 1:]
except ValueError:
    script_args = []

seed_value  = script_args[0] if len(script_args) > 0 else 'test_seed'
ship_dir    = script_args[1] if len(script_args) > 1 else '/tmp/ee_ship_pack'
bake_size   = int(script_args[2]) if len(script_args) > 2 else 1024
ship_name   = script_args[3] if len(script_args) > 3 else f"ee_{seed_value}"

plugin_dir = os.path.dirname(os.path.abspath(__file__))
if plugin_dir not in sys.path:
    sys.path.insert(0, plugin_dir)

import bpy
import ee_ship_generator

BAKE_SAMPLES = 16
BAKE_MARGIN  = 8


def fail(msg):
    print(f"[pack] FAILED: {msg}", file=sys.stderr)
    sys.exit(1)


def unwrap(obj):
    """EE binds baked textures through UVs, so cube projection won't do:
    it overlaps same-facing faces. Angle-limit seams + angle-based unwrap
    produce a non-overlapping atlas (smart_project can't be relied on
    headless; this path is pure-math)."""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=radians(66), island_margin=0.02)
    bpy.ops.object.mode_set(mode='OBJECT')
    uv_layers = obj.data.uv_layers
    if not uv_layers or not uv_layers.active:
        fail("unwrap produced no UV layer")


def make_image(name, noncolor=False):
    img = bpy.data.images.new(name, bake_size, bake_size, alpha=False)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    return img


def set_bake_target(img):
    """Every material needs a selected image node pointing at the bake
    target; Cycles writes to each material's active image node."""
    for mat in obj.data.materials:
        ntree = mat.node_tree
        node = ntree.nodes.new('ShaderNodeTexImage')
        node.image = img
        ntree.nodes.active = node
        node.select = True


def clear_bake_targets():
    for mat in obj.data.materials:
        ntree = mat.node_tree
        for node in list(ntree.nodes):
            if node.type == 'TEX_IMAGE' and node.image and node.image.name.startswith('bake_'):
                ntree.nodes.remove(node)


def save_bake(img, path):
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    print(f"[pack] wrote {os.path.basename(path)}")


def bake(img, **kwargs):
    set_bake_target(img)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(**kwargs)
    clear_bake_targets()


bpy.ops.wm.read_factory_settings(use_empty=True)

print(f"[pack] Generating seed={seed_value!r} ship={ship_name!r} size={bake_size}")
obj = ee_ship_generator.generate_spaceship(random_seed=seed_value)
if not obj or len(obj.data.polygons) == 0:
    fail("no mesh generated")

unwrap(obj)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.render.bake.margin = BAKE_MARGIN

os.makedirs(ship_dir, exist_ok=True)

# --- diffuse albedo -> _color
img = make_image('bake_color')
bake(img, type='DIFFUSE', pass_filter={'COLOR'})
save_bake(img, os.path.join(ship_dir, f"{ship_name}_color.png"))

# --- emission -> _illumination. Only the deliberately-emissive materials
# bake through, clamped to strength 1 (EE applies its own intensity, and
# >1 would clip to white on 8-bit save); everything else is forced to 0,
# as their Principled emission color defaults to white.
img = make_image('bake_illum')
for mat in obj.data.materials:
    for node in mat.node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            node.inputs['Emission Strength'].default_value = \
                1.0 if mat.name in ('exhaust_burn', 'glow_disc') else 0.0
bake(img, type='EMIT')
save_bake(img, os.path.join(ship_dir, f"{ship_name}_illumination.png"))

# --- tangent-space normals -> _normal (captures the box-projected hull
# normal map and the bevel shading, consistent with this unwrap)
img = make_image('bake_normal', noncolor=True)
bake(img, type='NORMAL', normal_space='TANGENT')
save_bake(img, os.path.join(ship_dir, f"{ship_name}_normal.png"))

# --- specular: constant across all materials, no bake needed
import array
img = make_image('bake_spec')
img.pixels.foreach_set(array.array('f', [0.1, 0.1, 0.1, 1.0] * (bake_size * bake_size)))
save_bake(img, os.path.join(ship_dir, f"{ship_name}_specular.png"))

# --- geometry: Blender returns 0 even when the script tracebacks, so
# every step past the bakes is guarded and exits non-zero itself
obj_path = os.path.join(ship_dir, f"{ship_name}.obj")
try:
    bpy.ops.wm.obj_export(filepath=obj_path,
                          apply_modifiers=True,
                          export_triangulated_mesh=True,
                          export_materials=False,
                          export_uv=True,
                          export_normals=True,
                          export_colors=False)
except Exception as exc:
    fail(f"OBJ export: {exc}")

for path in (f"{ship_name}.obj", f"{ship_name}_color.png",
             f"{ship_name}_illumination.png", f"{ship_name}_specular.png",
             f"{ship_name}_normal.png"):
    full = os.path.join(ship_dir, path)
    if not os.path.isfile(full) or os.path.getsize(full) == 0:
        fail(f"missing output: {path}")

print("[pack] OK")
