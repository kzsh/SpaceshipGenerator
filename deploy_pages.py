#!/usr/bin/env python3
"""Build the Pages site from output/ and push it to the gh-pages branch.

The published tree is what the gallery viewer needs: viewer.html as
index.html, manifest.json, one <seed>/ directory per ship with its
.gltf and .bin, and shared/ holding each unique texture once. .blend,
.obj and .mtl files stay local.

Usage:
    python3 deploy_pages.py             # build and push
    python3 deploy_pages.py --dry-run   # build only, report size

Requires push access to origin and Pages enabled for the gh-pages branch
(Settings -> Pages -> Source: gh-pages, root) once, by hand.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = os.path.join(HERE, 'output')
REMOTE = 'origin'
BRANCH = 'gh-pages'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def build_site(dest):
    """Populate dest/ with the published tree. Return (ships, bytes)."""
    seeds = sorted(
        e.name for e in os.scandir(OUTPUT)
        if e.is_dir() and any(f.endswith('.gltf') for f in os.listdir(e.path))
    )

    # Unique textures, keyed by content; anything in 2+ ship dirs goes to shared/
    by_hash = {}
    for seed in seeds:
        ship_dir = os.path.join(OUTPUT, seed)
        for name in os.listdir(ship_dir):
            if name.endswith('.png'):
                path = os.path.join(ship_dir, name)
                by_hash.setdefault(sha256(path), (name, set()))[1].add(path)
    shared_names = {name for name, paths in by_hash.values() if len(paths) > 1}

    shared_dir = os.path.join(dest, 'shared')
    os.makedirs(shared_dir, exist_ok=True)
    total = 0
    for digest, (name, paths) in by_hash.items():
        if name in shared_names:
            total += os.path.getsize(next(iter(paths)))
            shutil.copy(next(iter(paths)), os.path.join(shared_dir, name))

    for seed in seeds:
        ship_dir = os.path.join(OUTPUT, seed)
        out_dir = os.path.join(dest, seed)
        os.makedirs(out_dir, exist_ok=True)
        for name in os.listdir(ship_dir):
            src = os.path.join(ship_dir, name)
            if name.endswith('.gltf'):
                with open(src) as f:
                    text = f.read()
                for shared in shared_names:
                    text = re.sub(r'("uri"\s*:\s*")' + re.escape(shared) + '"',
                                  r'\g<1>../shared/' + shared + '"', text)
                with open(os.path.join(out_dir, name), 'w') as f:
                    f.write(text)
                total += len(text)
            elif name.endswith('.bin'):
                shutil.copy(src, os.path.join(out_dir, name))
                total += os.path.getsize(src)
            elif name not in shared_names:
                shutil.copy(src, os.path.join(out_dir, name))
                total += os.path.getsize(src)

    shutil.copy(os.path.join(HERE, 'viewer.html'), os.path.join(dest, 'index.html'))
    shutil.copy(os.path.join(OUTPUT, 'manifest.json'), os.path.join(dest, 'manifest.json'))
    return len(seeds), total


def git(*args, cwd=None, check=True):
    result = subprocess.run(
        ('git',) + args, cwd=cwd,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if check and result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result


def push_site(staging):
    url = git('remote', 'get-url', REMOTE, cwd=HERE).stdout.strip()
    has_branch = git('ls-remote', '--exit-code', REMOTE, BRANCH,
                     cwd=HERE, check=False).returncode == 0
    if has_branch:
        # Cloned as origin, so the push below goes back to the same URL.
        git('clone', '--depth', '1', '--branch', BRANCH, url, staging, cwd=HERE)
        # Replace contents wholesale, keep the cloned .git for incremental push
        for entry in os.listdir(staging):
            if entry != '.git':
                path = os.path.join(staging, entry)
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    else:
        # staging exists already (TemporaryDirectory); git init accepts that
        git('init', '-q', '-b', BRANCH, staging)
        git('remote', 'add', REMOTE, url, cwd=staging)

    build_site(staging)

    git('add', '-A', cwd=staging)
    committed = git('commit', '-m', 'Deploy gallery', '--quiet',
                    cwd=staging, check=False).returncode == 0
    if not committed:
        print('[pages] no changes since last deploy')
        return
    git('push', REMOTE, f'HEAD:refs/heads/{BRANCH}', cwd=staging)
    print(f'[pages] pushed to {BRANCH}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true',
                        help='build the site tree and exit without pushing')
    args = parser.parse_args()

    if args.dry_run:
        staging = tempfile.mkdtemp(prefix='pages_')
        ships, total = build_site(staging)
        print(f'[pages] dry run: {ships} ships, {total / 1e6:.1f} MB -> {staging}')
        return

    with tempfile.TemporaryDirectory(prefix='pages_') as staging:
        push_site(staging)


if __name__ == '__main__':
    main()
