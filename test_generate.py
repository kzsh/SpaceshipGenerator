#!/usr/bin/env python3
"""
Test runner: invokes Blender headlessly to generate a spaceship and
verifies the exported output file.

Usage:
    python test_generate.py [--blender /path/to/blender] [--seed SEED] [--out OUTPUT.glb]
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Portable Blender extract bundled alongside this script may need stub libs
# for X11/GL symbols that are not called in --background mode.
BLENDER_LIB    = os.path.join(HERE, 'reference', 'blender', 'lib')
BLENDER_MESA   = os.path.join(HERE, 'reference', 'blender', 'lib', 'mesa')
BLENDER_STUBS  = os.path.join(HERE, 'reference', 'blender', 'lib', 'stubs')
DEFAULT_OUTPUT_STEM = os.path.join(HERE, 'output', 'spaceship')
DRIVER_SCRIPT  = os.path.join(HERE, 'test_headless.py')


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


def run_test(blender: str, seed: str, output: str) -> int:
    cmd = [
        blender,
        '--background',
        '--python', DRIVER_SCRIPT,
        '--',
        seed,
        output,
    ]
    print(f"[runner] Running: {' '.join(cmd)}\n")
    result = subprocess.run(cmd, env=build_env())
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description='Headless spaceship generation test')
    parser.add_argument('--blender', default=None, help='Path to blender binary')
    parser.add_argument('--seed',    default='test_seed', help='Random seed for generation')
    parser.add_argument('--out',  default=DEFAULT_OUTPUT_STEM, help='Output path stem (no extension)')
    parser.add_argument('--open', action='store_true', help='Open the generated .blend in Blender after export')
    args = parser.parse_args()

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

    rc = run_test(blender, args.seed, args.out)
    if rc == 0:
        outputs = [args.out + ext for ext in ('.blend', '.gltf', '.obj')]
        summary = ', '.join(
            f"{os.path.basename(p)} ({os.path.getsize(p)/1024:.1f} KB)"
            for p in outputs if os.path.isfile(p)
        )
        print(f"\n[runner] PASS — {summary}")
        if args.open:
            blend_path = args.out + '.blend'
            print(f"[runner] Opening {blend_path} ...")
            subprocess.Popen([blender, blend_path], env=build_env())
    else:
        print(f"\n[runner] FAIL — blender exited with code {rc}", file=sys.stderr)
    sys.exit(rc)


if __name__ == '__main__':
    main()
