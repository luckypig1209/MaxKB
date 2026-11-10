#!/usr/bin/env python3
"""Build both frontends and prepare a clean, checksummed offline image context."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# These files determine the inherited dependencies, native code and entrypoint.
RUNTIME_INPUTS = ['pyproject.toml', 'installer/sandbox.c', 'installer/init.sql',
                  'installer/Dockerfile', 'installer/Dockerfile-base',
                  'installer/start-all.sh', 'installer/start-maxkb.sh',
                  'installer/start-postgres.sh', 'installer/start-redis.sh']


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def dependency_lock(root):
    for name in ('ui/package-lock.json', 'ui/node_modules/.package-lock.json'):
        path = root / name
        if path.is_file():
            return path
    raise ValueError('No npm dependency lock found; install frontend dependencies first')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-commit', required=True)
    parser.add_argument('--base-image', required=True)
    parser.add_argument('--base-image-id', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if git('status', '--porcelain'):
        raise SystemExit('Release preparation requires a clean Git working tree')
    revision = git('rev-parse', 'HEAD')
    base = git('rev-parse', args.base_commit)
    subprocess.run(['git', 'merge-base', '--is-ancestor', base, revision], cwd=ROOT, check=True)
    changed = git('diff', '--name-only', base, revision, '--', *RUNTIME_INPUTS)
    if changed:
        raise SystemExit(f'Runtime dependencies changed; use a full build instead:\n{changed}')
    if args.output.exists():
        raise SystemExit('Output must not exist; use a new release directory')
    lock = dependency_lock(ROOT)
    lock_hash = hashlib.sha256(lock.read_bytes()).hexdigest()
    env = os.environ.copy()
    env.setdefault('NODE_OPTIONS', '--max-old-space-size=6144')
    for script in ('build', 'build-chat'):
        subprocess.run(['npm', 'run', script], cwd=ROOT / 'ui', env=env, check=True)
    if git('status', '--porcelain') or git('rev-parse', 'HEAD') != revision:
        raise SystemExit('Source changed during frontend compilation')
    with tempfile.TemporaryDirectory(prefix='bia-source-') as tmp:
        archive = Path(tmp) / 'source.tar'
        subprocess.run(['git', 'archive', '--format=tar', '-o', str(archive), revision],
                       cwd=ROOT, check=True)
        args.output.mkdir(parents=True)
        # This is our own git archive, not an externally supplied tar file.
        # System tar also supports the Python 3.9 shipped with older macOS.
        subprocess.run(['tar', '-xf', str(archive), '-C', str(args.output)], check=True)
    shutil.copytree(ROOT / 'ui/dist', args.output / 'ui/dist')
    # The slim production runtime has no gettext compiler; compile before upload.
    for po in sorted((args.output / 'apps/locales').rglob('*.po')):
        subprocess.run(['msgfmt', '-o', str(po.with_suffix('.mo')), str(po)], check=True)
    files = {}
    for relative in ('apps', 'ui/dist', 'ui/public', 'deploy'):
        for path in sorted((args.output / relative).rglob('*')):
            if path.is_file():
                files[path.relative_to(args.output).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    files['main.py'] = hashlib.sha256((args.output / 'main.py').read_bytes()).hexdigest()
    manifest = {'revision': revision, 'base_revision': base, 'base_image': args.base_image,
                'base_image_id': args.base_image_id, 'version': args.version,
                'prepared_at': datetime.now(timezone.utc).isoformat(),
                'node_version': subprocess.check_output(['node', '--version']).decode().strip(),
                'npm_version': subprocess.check_output(['npm', '--version']).decode().strip(),
                'npm_lock_file': lock.relative_to(ROOT).as_posix(),
                'npm_lock_sha256': lock_hash,
                'runtime_input_hashes': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                         for name in RUNTIME_INPUTS}, 'files': files}
    (args.output / 'release-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    subprocess.run(['python3', str(args.output / 'deploy/verify-release.py'),
                    '--root', str(args.output), '--files-only', '--expected-revision', revision], check=True)
    # No node_modules, local credentials, data or Git metadata enter the context.
    (args.output / '.dockerignore').write_text('.git\nui/node_modules\n__pycache__\n*.pyc\n')
    print(f'CONTEXT={args.output}\nREVISION={revision}')


if __name__ == '__main__':
    main()
