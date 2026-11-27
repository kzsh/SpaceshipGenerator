# Procedural Spaceship Generator

Generates bilaterally symmetric, keel-straight spaceship models headlessly in
Blender, targeting the [EmptyEpsilon](https://github.com/daid/EmptyEpsilon)
asset structure: bow at +x, engines at −x, z up, mirror symmetry about the
keel plane.

<table>
  <tr>
    <td><img src="screenshots/screenshot-1.png" width="320" alt="Generated ship in the viewer"></td>
    <td><img src="screenshots/screenshot-2.png" width="320" alt="Generated ship in the viewer"></td>
    <td><img src="screenshots/screenshot-3.png" width="320" alt="Generated ship in the viewer"></td>
  </tr>
  <tr>
    <td><img src="screenshots/screenshot-4.png" width="320" alt="Generated ship in the viewer"></td>
    <td><img src="screenshots/screenshot-5.png" width="320" alt="Generated ship in the viewer"></td>
    <td><img src="screenshots/screenshot-6.png" width="320" alt="Generated ship in the viewer"></td>
  </tr>
  <tr>
    <td><img src="screenshots/screenshot-7.png" width="320" alt="Generated ship in the viewer"></td>
    <td><img src="screenshots/screenshot-8.png" width="320" alt="Generated ship in the viewer"></td>
    <td><img src="screenshots/screenshot-9.png" width="320" alt="Generated ship in the viewer"></td>
  </tr>
</table>

## Credit

A fork of [a1studmuffin/SpaceshipGenerator](https://github.com/a1studmuffin/SpaceshipGenerator)
by Michael Davies, MIT-licensed; the upstream `LICENSE` is retained. The
`textures/` set (hull normal map), the bmesh construction approach, and the
headless harness descend from it. The original generator, add-on, and
documentation are preserved under `original-reference/`.

`ee_ship_generator.py` is a new implementation, not a modified copy of the
upstream script: the hull is lofted as a tapering tube with all perturbations
constrained to the keel axis, where upstream perturbs a free extrusion chain
and mirrors by coin flip.

## Requirements

- [uv](https://docs.astral.sh/uv/)
- A Blender 4.x portable build extracted to `reference/blender/`

Download a portable build from [blender.org/download](https://www.blender.org/download/) and extract it so that `reference/blender/blender` is the executable.

## Generate a model

```sh
uv run python test_generate.py
```

This runs Blender headlessly, generates a spaceship, and writes the following files to `output/<seed>/`:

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

## Deploy the gallery to GitHub Pages

```sh
python3 deploy_pages.py
```

Pushes the viewer plus glTF files from `output/` to the `gh-pages` branch.
Requires Pages enabled for that branch (Settings → Pages). See the script
docstring.

## Load a ship in EmptyEpsilon without a pack

See [loading a ship without a pack](docs/loading-without-a-pack.md) to use `ee_pack.py` output directly from EmptyEpsilon's `resources/`.

## How it works

`test_generate.py` is the outer runner. It locates the Blender binary, sets up `LD_LIBRARY_PATH` for the portable build's Mesa and stub X11 libraries, then invokes:

```sh
blender --background --python test_headless.py -- <seed> <output-stem> <generator-module>
```

`test_headless.py` runs inside Blender's embedded Python interpreter, where `bpy` and `bmesh` are available. It clears the default scene, imports the generator module (`ee_ship_generator` by default), generates the mesh, verifies vertex and face counts, then exports glTF and OBJ. It exits with a non-zero code on any failure.

The stub libraries under `reference/blender/lib/stubs/` satisfy the dynamic linker for X11 symbols (`libXxf86vm`, `libXfixes`, `libXi`, `libXkbcommon`, `libdrm`) that Blender links against but never calls in `--background` mode.
