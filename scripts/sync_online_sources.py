"""Publish canonical computational Python modules for the browser worker.

Run python scripts/sync_online_sources.py after changing the shared processors.
Use --check in CI to detect stale browser copies without modifying files.
"""
from pathlib import Path
import argparse
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ['audio_lab/__init__.py', 'audio_lab/converter.py', 'audio_lab/composer.py', 'visualize_pulsar.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    hashes = {}
    for relative in SOURCES:
        data = (ROOT / relative).read_bytes()
        target = ROOT / 'docs' / 'online' / 'python' / relative
        hashes[relative] = hashlib.sha256(data).hexdigest()
        if args.check:
            if not target.is_file() or target.read_bytes() != data:
                parser.exit(1, f'Stale browser source: {relative}\nRun python scripts/sync_online_sources.py\n')
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    manifest = ROOT / 'docs' / 'online' / 'python' / 'sources.json'
    if args.check:
        if not manifest.is_file() or json.loads(manifest.read_text(encoding='utf-8')) != hashes:
            parser.exit(1, 'Stale browser source manifest\n')
    else:
        manifest.write_text(json.dumps(hashes, indent=2) + '\n', encoding='utf-8')
    print('Browser Python sources match canonical processors')


if __name__ == '__main__':
    main()
