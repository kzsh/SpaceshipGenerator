# Loading a ship without a pack

EmptyEpsilon reads assets from loose directories as well as `.pack` files (`src/init/resources.cpp`). A ship from `ee_pack.py` can be loaded straight from `tmp/<pack>/<ship>/`, skipping `pack_gen.py` and `copy_packs.sh` in EmptyEpsilonLicencedAssets.

## Steps

Generate the ship as usual:

```sh
uv run python ee_pack.py --seed my_seed
```

Copy the ship directory into EmptyEpsilon's `resources/`:

```sh
cp -r tmp/EEProcedural.pack/ee_my_seed ~/src/remote/daid/EmptyEpsilon/resources/
```

Append the `ModelData` block printed by `ee_pack.py` to `EmptyEpsilon/scripts/model_data.lua`, changing the mesh extension from `.model` to `.obj`:

```lua
model:setMesh("ee_my_seed/ee_my_seed.obj")
```

Texture paths stay as printed. Paths are relative to the resource root, so `resources/` is omitted.

## Equivalence with the packed model

`pack_gen.py` converts the OBJ to `.model` by swapping Y and Z, flipping V, and fan-triangulating faces. EmptyEpsilon's OBJ loader (`src/mesh.cpp`) applies the same transforms at load time, so the result matches the packed model. Two conditions apply:

- Every face must be `v/vt/vn`. The loader rejects `v//vn` and bare `v` faces. `ee_pack_headless.py` writes full triplets.
- `contents.txt` extras (`scale`, `rotate`, `move_x`, `move_y`, `move_z`, `normals`) are applied only by `pack_gen.py`. `ee_pack.py` writes none, but a hand-edited entry with extras will not match when loaded loose.

`pack_gen.py` also rewrites images as optimized PNG and derives `_normal` maps from `_bump` maps. The generator already writes `_normal.png`, so neither step is needed here.

## Other resource directories

EmptyEpsilon also searches `~/.emptyepsilon/resources/`, `~/.emptyepsilon/scripts/`, and `resources/mods/<mod>/` when the `mod` preference is set. Precedence between a file in these and the same path under the repo's `resources/` or `scripts/` has not been verified, so a copy of `model_data.lua` under `~/.emptyepsilon/scripts/` may be shadowed by the repo's.
