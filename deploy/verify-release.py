#!/usr/bin/env python3
"""Verify the immutable application payload, optionally checking Django behavior."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys


def verify_files(root, expected_revision=None):
    manifest = json.loads((root / 'release-manifest.json').read_text())
    if expected_revision and manifest['revision'] != expected_revision:
        raise ValueError('release revision does not match the expected revision')
    files = manifest['files']
    if not files or not any(name.startswith('apps/') for name in files):
        raise ValueError('release manifest has no backend payload')
    for entry in ('ui/dist/admin/index.html', 'ui/dist/chat/index.html'):
        if entry not in files:
            raise ValueError(f'release manifest is missing {entry}')
    for name, expected in files.items():
        path = (root / name).resolve()
        if os.path.commonpath([str(root.resolve()), str(path)]) != str(root.resolve()):
            raise ValueError('release manifest contains a path outside the application')
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f'release file checksum mismatch: {name}')
    return manifest


def verify_runtime(root):
    from datetime import datetime, timezone

    sys.path.insert(0, str(root / 'apps'))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'maxkb.settings')
    import django
    django.setup()
    from django.conf import settings
    from models_provider.constants.model_provider_constants import ModelProvideConstants
    from opportunity.serializers.common import model_time

    if 'model_zhiyun_provider' not in ModelProvideConstants.__members__:
        raise ValueError('Zhiyun provider is missing from the runtime registry')
    if settings.TIME_ZONE != 'Asia/Shanghai':
        raise ValueError('runtime business timezone must be Asia/Shanghai')
    value = model_time(datetime(2026, 11, 10, 8, 0, tzinfo=timezone.utc))
    if value != '2026-11-10T16:00:00+08:00':
        raise ValueError('runtime time serialization did not convert UTC to Shanghai')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--expected-revision')
    parser.add_argument('--files-only', action='store_true')
    args = parser.parse_args()
    try:
        manifest = verify_files(args.root, args.expected_revision)
        if not args.files_only:
            verify_runtime(args.root)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f'RELEASE CHECK FAILED: {exc}') from exc
    print(json.dumps({'status': 'PASS', 'revision': manifest['revision'],
                      'files': len(manifest['files']), 'runtime': not args.files_only}))


if __name__ == '__main__':
    main()
