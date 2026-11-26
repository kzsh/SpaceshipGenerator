#!/usr/bin/env python3
"""
Build an EmptyEpsilon pack tree from generated ships.

    uv run python ee_pack.py --seed my_seed
    uv run python ee_pack.py --seed my_seed --size 2048 --pack EEProcedural.pack

Writes tmp/<pack>/<ship>/ (OBJ + EE maps) and maintains tmp/<pack>/contents.txt.
Copy the pack directory into EmptyEpsilonLicencedAssets and run its
pack_gen.py to produce the .pack bundle for the game.
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_generate import find_blender, build_env

DRIVER_SCRIPT = os.path.join(HERE, 'ee_pack_headless.py')

MODEL_DATA_TEMPLATE = """
-- append to EmptyEpsilon/scripts/model_data.lua
model = ModelData()
model:setName("{ship}")
model:setMesh("{ship}/{ship}.model")
model:setTexture("{ship}/{ship}_color.png")
model:setSpecular("{ship}/{ship}_specular.png")
model:setIllumination("{ship}/{ship}_illumination.png")
model:setNormalMap("{ship}/{ship}_normal.png")
model:setScale(20)
model:setRadius(100)
model:addEngineEmitter(-70, 0, 0, 0.2, 0.2, 1.0, 8.0)
"""


def update_contents(pack_dir, ship):
    """contents.txt lists every file of every ship in the pack."""
    lines = []
    ship_dirs = sorted(d for d in os.listdir(pack_dir)
                       if os.path.isdir(os.path.join(pack_dir, d)))
    for name in ship_dirs:
        files = sorted(os.listdir(os.path.join(pack_dir, name)))
        for f in files:
            if f.endswith('.blend'):
                continue
            lines.append(f"{name}/{f}")
    path = os.path.join(pack_dir, 'contents.txt')
    with open(path, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f"[pack] contents.txt: {len(lines)} entries")


def main():
    parser = argparse.ArgumentParser(description='EE pack export')
    parser.add_argument('--seed', required=True)
    parser.add_argument('--ship', default=None, help='Ship/model name (default ee_<seed>)')
    parser.add_argument('--pack', default='EEProcedural.pack')
    parser.add_argument('--size', type=int, default=1024, help='Bake resolution')
    parser.add_argument('--blender', default=None)
    args = parser.parse_args()

    blender = args.blender or find_blender()
    if not blender:
        print("[pack] ERROR: blender not found (see test_generate.py hints)", file=sys.stderr)
        sys.exit(2)

    ship = args.ship or f"ee_{args.seed}"
    pack_dir = os.path.join(HERE, 'tmp', args.pack)
    ship_dir = os.path.join(pack_dir, ship)
    os.makedirs(ship_dir, exist_ok=True)

    cmd = [blender, '--background', '--python', DRIVER_SCRIPT, '--',
           args.seed, ship_dir, str(args.size), ship]
    result = subprocess.run(cmd, env=build_env())
    if result.returncode != 0:
        print(f"[pack] FAIL: blender exited {result.returncode}", file=sys.stderr)
        sys.exit(result.returncode)

    update_contents(pack_dir, ship)
    print(f"[pack] ship '{ship}' in {pack_dir}")
    print(MODEL_DATA_TEMPLATE.format(ship=ship))
    print(f"[pack] next: copy {args.pack} into EmptyEpsilonLicencedAssets, "
          f"run ./pack_gen.py {args.pack} && ./copy_packs.sh")


if __name__ == '__main__':
    main()
