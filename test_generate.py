#!/usr/bin/env python3
"""
Headless spaceship generation runner.

Single ship:
    python test_generate.py --seed my_seed

Batch (each ship gets its own output/<seed>/ subdirectory):
    python test_generate.py --count 10

Open in Blender after generating:
    python test_generate.py --seed my_seed --open
"""

import argparse
import json
import os
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Portable Blender extract bundled alongside this script may need stub libs
# for X11/GL symbols that are not called in --background mode.
BLENDER_LIB    = os.path.join(HERE, 'reference', 'blender', 'lib')
BLENDER_MESA   = os.path.join(HERE, 'reference', 'blender', 'lib', 'mesa')
BLENDER_STUBS  = os.path.join(HERE, 'reference', 'blender', 'lib', 'stubs')
DRIVER_SCRIPT  = os.path.join(HERE, 'test_headless.py')

# gen key -> (generator module, output file stem)
GENERATORS = {
    'ee': ('ee_ship_generator', 'ee_ship'),
}


def find_blender() -> str:
    """Return path to blender binary, searching common locations."""
    candidates = [
        'blender',                                       # on PATH
        os.path.join(HERE, 'reference', 'blender', 'blender'),  # portable extract under reference/
        os.path.expanduser('~/blender/blender'),
        '/usr/bin/blender',
        '/usr/local/bin/blender',
        '/opt/blender/blender',
    ]
    # Also scan for any other portable extract sitting beside this script
    for entry in os.listdir(HERE):
        candidate = os.path.join(HERE, entry, 'blender')
        if candidate not in candidates and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            candidates.insert(0, candidate)

    env = build_env()
    for c in candidates:
        try:
            result = subprocess.run(
                [c, '--version'],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=10,
                env=env,
            )
            if result.returncode == 0:
                return c
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    return None


def build_env() -> dict:
    """Augment PATH/LD_LIBRARY_PATH for portable Blender."""
    env = os.environ.copy()
    extra_lib_dirs = [d for d in [BLENDER_STUBS, BLENDER_MESA, BLENDER_LIB] if os.path.isdir(d)]
    if extra_lib_dirs:
        existing = env.get('LD_LIBRARY_PATH', '')
        env['LD_LIBRARY_PATH'] = ':'.join(extra_lib_dirs + ([existing] if existing else []))
    return env


def run_one(blender: str, seed: str, stem: str, module: str) -> int:
    cmd = [
        blender,
        '--background',
        '--python', DRIVER_SCRIPT,
        '--',
        seed,
        stem,
        module,
    ]
    print(f"[runner] seed={seed}  out={stem}")
    result = subprocess.run(cmd, env=build_env())
    return result.returncode


def update_output(_new_seeds: list[str]) -> None:
    """Rebuild output/manifest.json from disk contents, tagging each ship
    with the generator that produced it."""
    output_dir    = os.path.join(HERE, 'output')
    manifest_path = os.path.join(output_dir, 'manifest.json')

    os.makedirs(output_dir, exist_ok=True)

    entries = []
    for entry in sorted(os.scandir(output_dir), key=lambda e: e.name):
        if not entry.is_dir():
            continue
        for module, stem in GENERATORS.values():
            if os.path.isfile(os.path.join(entry.path, stem + '.gltf')):
                entries.append({'seed': entry.name, 'gen': stem, 'file': stem + '.gltf'})

    with open(manifest_path, 'w') as f:
        json.dump(entries, f, indent=2)


def summarise(stem: str) -> str:
    outputs = [stem + ext for ext in ('.blend', '.gltf', '.obj')]
    return ', '.join(
        f"{os.path.basename(p)} ({os.path.getsize(p)/1024:.1f} KB)"
        for p in outputs if os.path.isfile(p)
    )


def main():
    parser = argparse.ArgumentParser(description='Headless spaceship generation')
    parser.add_argument('--blender', default=None,        help='Path to blender binary')
    parser.add_argument('--seed',    default=None,        help='Seed for a single ship (default: random)')
    parser.add_argument('--out',     default=None,        help='Output path stem for a single ship')
    parser.add_argument('--count',   type=int, default=1, help='Number of ships to generate (each gets its own output/<seed>/ dir)')
    parser.add_argument('--open',    action='store_true', help='Open the .blend in Blender after generating (single ship only)')
    parser.add_argument('--gen',     default='ee', choices=sorted(GENERATORS), help='Which generator to run')
    args = parser.parse_args()

    module, file_stem = GENERATORS[args.gen]

    blender = args.blender or find_blender()
    if not blender:
        print(
            "[runner] ERROR: blender not found.\n"
            "  • Install via your package manager, OR\n"
            "  • Download a portable build from https://www.blender.org/download/\n"
            "    and extract it next to this script, OR\n"
            "  • Pass --blender /path/to/blender",
            file=sys.stderr,
        )
        sys.exit(2)

    if args.count > 1:
        # Batch mode: each ship goes into output/<seed>/<file stem>
        seeds  = [secrets.token_hex(4) for _ in range(args.count)]
        failed = []
        for i, seed in enumerate(seeds):
            stem = os.path.join(HERE, 'output', seed, file_stem)
            os.makedirs(os.path.dirname(stem), exist_ok=True)
            rc = run_one(blender, seed, stem, module)
            if rc == 0:
                print(f"  [{i+1}/{args.count}] OK — {summarise(stem)}")
            else:
                print(f"  [{i+1}/{args.count}] FAIL (seed={seed})", file=sys.stderr)
                failed.append(seed)
        succeeded = [s for s in seeds if s not in failed]
        update_output(succeeded)
        if failed:
            print(f"\n[runner] {len(failed)} failed: {failed}", file=sys.stderr)
            sys.exit(1)
        print(f"\n[runner] {args.count} ships in output/  —  open output/index.html to browse")
    else:
        # Single ship
        seed = args.seed or secrets.token_hex(4)
        stem = args.out or os.path.join(HERE, 'output', seed, file_stem)
        os.makedirs(os.path.dirname(stem), exist_ok=True)
        rc = run_one(blender, seed, stem, module)
        if rc == 0:
            update_output([seed])
            print(f"\n[runner] PASS — {summarise(stem)}")
            if args.open:
                blend_path = stem + '.blend'
                print(f"[runner] Opening {blend_path} ...")
                subprocess.Popen([blender, blend_path], env=build_env())
        else:
            print(f"\n[runner] FAIL — blender exited with code {rc}", file=sys.stderr)
        sys.exit(rc)


if __name__ == '__main__':
    main()
