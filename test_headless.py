#!/usr/bin/env python3
"""
Blender headless driver script.

Run with:
    blender --background --python test_headless.py -- [seed] [output_stem] [module]

Blender embeds its own Python interpreter, so bpy/bmesh are available.
Everything after ' -- ' in the argv is forwarded to this script.

Exit codes:
    0  success, model exported to output path
    1  generation or export error
"""

import os
import sys

import bpy

# ── Parse args passed after the ' -- ' separator ─────────────────────────────
argv = sys.argv
try:
    sep = argv.index('--')
    script_args = argv[sep + 1:]
except ValueError:
    script_args = []

seed_value  = script_args[0] if len(script_args) > 0 else 'test_seed'
output_stem = script_args[1] if len(script_args) > 1 else os.path.join(plugin_dir, 'output', 'ee_ship')
generator_module = script_args[2] if len(script_args) > 2 else 'ee_ship_generator'

# ── Make sure the plugin directory is importable ──────────────────────────────
plugin_dir = os.path.dirname(os.path.abspath(__file__))
if plugin_dir not in sys.path:
    sys.path.insert(0, plugin_dir)

import importlib

generator = importlib.import_module(generator_module)

# ── Clear Blender's default scene (cube, light, camera are pre-loaded) ────────
bpy.ops.wm.read_factory_settings(use_empty=True)

# ── Generate the spaceship ────────────────────────────────────────────────────
print(f"\n[test] Generating spaceship with seed={seed_value!r} ...")
try:
    obj = generator.generate_spaceship(random_seed=seed_value)
except Exception as exc:
    print(f"[test] FAILED during generation: {exc}", file=sys.stderr)
    sys.exit(1)

# ── Basic sanity checks on the mesh ──────────────────────────────────────────
mesh = obj.data
vert_count = len(mesh.vertices)
face_count  = len(mesh.polygons)
print(f"[test] Mesh: {vert_count} vertices, {face_count} faces")

if vert_count == 0:
    print("[test] FAILED: mesh has no vertices", file=sys.stderr)
    sys.exit(1)

if face_count == 0:
    print("[test] FAILED: mesh has no faces", file=sys.stderr)
    sys.exit(1)

# ── Export ────────────────────────────────────────────────────────────────────
os.makedirs(os.path.dirname(os.path.abspath(output_stem)), exist_ok=True)

gltf_path = output_stem + '.gltf'
obj_path  = output_stem + '.obj'

blend_path = output_stem + '.blend'
print(f"[test] Saving .blend to {blend_path} ...")
try:
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
except Exception as exc:
    print(f"[test] FAILED saving .blend: {exc}", file=sys.stderr)
    sys.exit(1)

print(f"[test] Exporting glTF to {gltf_path} ...")
try:
    bpy.ops.export_scene.gltf(
        filepath=gltf_path,
        export_format='GLTF_SEPARATE',  # textures as sibling PNGs
        export_image_format='AUTO',     # keeps source PNG format
        use_selection=False,
        export_apply=True,              # bake modifiers (bevel) into exported geometry
    )
except Exception as exc:
    print(f"[test] FAILED during glTF export: {exc}", file=sys.stderr)
    sys.exit(1)

print(f"[test] Exporting OBJ to {obj_path} ...")
try:
    bpy.ops.wm.obj_export(
        filepath=obj_path,
        apply_modifiers=True,
        export_materials=True,
        export_triangulated_mesh=True,
    )
except Exception as exc:
    print(f"[test] FAILED during OBJ export: {exc}", file=sys.stderr)
    sys.exit(1)

failed = [p for p in (gltf_path, obj_path) if not os.path.isfile(p) or os.path.getsize(p) == 0]
if failed:
    print(f"[test] FAILED: missing or empty outputs: {failed}", file=sys.stderr)
    sys.exit(1)

for path in (gltf_path, obj_path):
    size_kb = os.path.getsize(path) / 1024
    print(f"[test] OK — {os.path.basename(path)} ({size_kb:.1f} KB)")
