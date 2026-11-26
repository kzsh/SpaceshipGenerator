# Headless Testing and Export

These scripts generate and export a spaceship model without opening Blender's UI.

## Requirements

- [uv](https://docs.astral.sh/uv/)
- A Blender 4.x portable build extracted to `reference/blender/`

Download a portable build from [blender.org/download](https://www.blender.org/download/) and extract it so that `reference/blender/blender` is the executable.

## Generate a model

```sh
uv run python test_generate.py
```

This runs Blender headlessly, generates a spaceship, and writes the following files to `output/`:

| File | Contents |
|---|---|
| `ee_ship.gltf` | Scene and material graph (JSON) |
| `ee_ship.bin` | Geometry buffers |
| `hull_normal.png` | Hull normal map |
| `ee_ship.obj` | Triangulated mesh |
| `ee_ship.mtl` | OBJ material definitions |
| `ee_ship.blend` | Full Blender scene |

### Options

`--seed SEED` controls the random generation. The same seed always produces the same model.

```sh
uv run python test_generate.py --seed my_ship
```

`--out STEM` overrides the output path stem (no extension).

```sh
uv run python test_generate.py --out /tmp/my_ship
```

`--blender PATH` points to a Blender binary if it is not under `reference/blender/` or on `PATH`.

```sh
uv run python test_generate.py --blender /opt/blender/blender
```

## View the gallery

```sh
python3 serve.py
```

## How it works

`test_generate.py` is the outer runner. It locates the Blender binary, sets up `LD_LIBRARY_PATH` for the portable build's Mesa and stub X11 libraries, then invokes:

```sh
blender --background --python test_headless.py -- <seed> <output-stem> <generator-module>
```

`test_headless.py` runs inside Blender's embedded Python interpreter, where `bpy` and `bmesh` are available. It clears the default scene, imports the generator module (`ee_ship_generator` by default), generates the mesh, verifies vertex and face counts, then exports glTF and OBJ. It exits with a non-zero code on any failure.

The stub libraries under `reference/blender/lib/stubs/` satisfy the dynamic linker for X11 symbols (`libXxf86vm`, `libXfixes`, `libXi`, `libxkbcommon`, `libdrm`) that Blender links against but never calls in `--background` mode.
