#!/usr/bin/env python3
"""Build a prepared context on native Linux amd64, without network downloads."""
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest = json.loads((ROOT / 'release-manifest.json').read_text())
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'amd64'):
        raise SystemExit('Build this release on a native Linux x86_64 host')
    base = json.loads(subprocess.check_output(['docker', 'image', 'inspect', manifest['base_image']]))[0]
    if base['Id'] != manifest['base_image_id'] or (base['Os'], base['Architecture']) != ('linux', 'amd64'):
        raise SystemExit('Base image identity or architecture does not match the manifest')
    daemon_arch = subprocess.check_output(['docker', 'info', '--format', '{{.Architecture}}']).decode().strip()
    if daemon_arch not in ('x86_64', 'amd64'):
        raise SystemExit('Docker daemon must run on native x86_64')
    subprocess.run([sys.executable, str(ROOT / 'deploy/verify-release.py'),
                    '--root', str(ROOT), '--files-only'], check=True)
    image = f"bia:{manifest['version']}-{manifest['revision'][:9]}-amd64"
    command = ['docker', 'build', '--network=none', '--platform=linux/amd64',
               '-f', 'installer/Dockerfile-runtime-update',
               '--build-arg', f"BIA_BASE_IMAGE={manifest['base_image']}",
               '--build-arg', f"BIA_BASE_IMAGE_ID={manifest['base_image_id']}",
               '--build-arg', f"BIA_REVISION={manifest['revision']}",
               '--build-arg', f"BIA_VERSION={manifest['version']}", '-t', image, '.']
    subprocess.run(command, cwd=ROOT, check=True)
    subprocess.run(['docker', 'run', '--rm', '--network=none', '--entrypoint', 'python',
                    image, 'deploy/verify-release.py', '--files-only',
                    '--expected-revision', manifest['revision']], check=True)
    info = json.loads(subprocess.check_output(['docker', 'image', 'inspect', image]))[0]
    print(json.dumps({'image': image, 'id': info['Id'], 'platform': 'linux/amd64',
                      'revision': manifest['revision']}))


if __name__ == '__main__':
    main()
