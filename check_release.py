"""Run the release checks that must pass before tagging Strident.AI.

    python check_release.py

Runs the version contract, the manifest check, the signature check and the protected-tag
check. Exits 0 only when all of them pass. Does not regenerate anything.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import verify_manifest


def run(label, argv):
    print('== ' + label + ' ==', flush=True)
    result = subprocess.run(argv, cwd=ROOT)
    if result.returncode != 0:
        print('FAILED: ' + label, flush=True)
        return False
    return True


def check_signature():
    print('== signature ==', flush=True)
    found = verify_manifest.signature_problems(ROOT)
    if found:
        print('This commit ships release_key.json, so SHA256SUMS.txt must carry a matching SHA256SUMS.sig:')
        for message in found:
            print('  ' + message)
        print('FAILED: signature', flush=True)
        return False
    print('Release signature: no key in this commit, or SHA256SUMS.sig verifies.')
    return True


def main():
    if not run('version contract', [sys.executable, str(ROOT / 'check_version_contract.py')]):
        return 1
    if not run('manifest', [sys.executable, str(ROOT / 'verify_manifest.py')]):
        return 1
    if not check_signature():
        return 1
    if not run('protected tags', [sys.executable, str(ROOT / 'check_protected_tags.py')]):
        return 1
    print('All release checks passed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())