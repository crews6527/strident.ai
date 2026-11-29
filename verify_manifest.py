"""Verify or regenerate SHA256SUMS.txt from the tracked source tree.

    python verify_manifest.py            # report problems, change nothing
    python verify_manifest.py --write    # regenerate in the committed order, then verify

The manifest cannot hash itself, so it is excluded. Existing entries keep their committed
order; a newly tracked file is inserted at its sorted position and a file that is no longer
tracked is removed and reported. A shipped file that is not tracked yet is an error: it is
left out of the manifest, so the package would fail its own checksum check.

Once release_key.json is committed the manifest must also carry a SHA256SUMS.sig that
verifies with that key, so an unsigned release commit cannot pass; --write skips that
check because it has just rewritten the manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import apply_update

MANIFEST = 'SHA256SUMS.txt'
REQUIRED = ('main.py', 'pcs_agent/runtime.py', 'pcs_agent/compliance.py',
            'requirements.txt', 'verify_app.py')


def parse(text):
    """Return [(digest, name), ...] for manifest text, rejecting unusable lines."""
    entries, seen = [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        digest, separator, name = line.partition('  ')
        if not separator or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError(f'line {number} is not "<sha256>  <path>: {line!r}')
        if not name or name in seen:
            raise ValueError(f'line {number} repeats or omits a path: {name!r}')
        if not apply_update.source_path_allowed(name) or name == MANIFEST:
            raise ValueError(f'line {number} names a path this package does not ship: {name!r}')
        seen.add(name)
        entries.append((digest, name))
    return entries


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shipped(names):
    """Tracked or untracked paths that belong in SHA256SUMS.txt, sorted.

    The manifest and its detached signature cannot be part of what they cover.
    """
    return sorted(n for n in names if n and apply_update.shipped_file(n))


def regenerate(root, tracked, committed):
    """Build manifest lines for `tracked`, keeping the committed order.

    Returns (lines, added, removed).
    """
    root = Path(root)
    keep = [name for name in committed if name in tracked]
    removed = [name for name in committed if name not in tracked]
    added = []
    for name in sorted(set(tracked) - set(committed)):
        index = 0
        while index < len(keep) and keep[index] < name:
            index += 1
        keep.insert(index, name)
        added.append(name)
    lines = [f'{digest(root / name)}  {name}' for name in keep]
    return lines, added, removed


def problems(root, tracked, untracked, entries, required=REQUIRED):
    """Every reason the manifest would fail apply_update.manifest_files or CI."""
    root = Path(root)
    listed = {name for _, name in entries}
    found = []
    for name in sorted(set(tracked) - listed):
        found.append('tracked but not listed: ' + name)
    for name in sorted(listed - set(tracked)):
        found.append('listed but not tracked: ' + name)
    for expected, name in entries:
        if name not in tracked:
            continue
        path = root / name
        if not path.is_file():
            found.append('listed but missing on disk: ' + name)
        elif digest(path) != expected:
            found.append('checksum failed: ' + name)
    for name in shipped(untracked):
        found.append('shipped file is not tracked yet, so it cannot be listed (git add it first): ' + name)
    for name in required:
        if name not in listed:
            found.append('package is incomplete, missing: ' + name)
    return found


def _git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          capture_output=True).stdout.decode('utf-8')


def tracked_files(root):
    return shipped(_git(root, 'ls-files', '-z').split('\0'))


def untracked_files(root):
    return shipped(_git(root, 'ls-files', '--others', '--exclude-standard', '-z').split('\0'))


def committed_order(root):
    """Entry order from the committed manifest."""
    try:
        text = _git(root, 'show', 'HEAD:' + MANIFEST)
    except subprocess.CalledProcessError:
        text = ''
    return [name for _, name in parse(text)]


def read_manifest(root):
    return parse((Path(root) / MANIFEST).read_text(encoding='utf-8'))


def signature_problems(root):
    """Reasons a repository that ships release_key.json is not correctly signed."""
    root = Path(root)
    if not (root/apply_update.RELEASE_KEY).is_file():
        return []  # nothing is expected until a key is published
    try:
        key = apply_update.release_key(root)
    except ValueError as exc:
        return [str(exc)]
    path = root/apply_update.SIGNATURE
    if not path.is_file():
        return [apply_update.RELEASE_KEY + ' is committed but ' + apply_update.SIGNATURE
                + ' is missing; sign the manifest with Sign-Release.ps1 and commit the signature with it']
    try:
        signature = json.loads(path.read_text(encoding='utf-8'))
        manifest = (root/MANIFEST).read_bytes()
    except (OSError, ValueError) as exc:
        return [apply_update.SIGNATURE + ' is not usable: ' + str(exc)]
    if not isinstance(signature, dict) or not apply_update.signature_ok(manifest, signature, key):
        return [apply_update.SIGNATURE + ' does not verify against ' + apply_update.RELEASE_KEY
                + '; the manifest changed after it was signed. Regenerate the manifest, sign it again, '
                'and commit both']
    return []


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true',
                        help='regenerate SHA256SUMS.txt in the committed order, then verify it')
    args = parser.parse_args(argv)
    root = Path('.')

    try:
        tracked = tracked_files(root)
        untracked = untracked_files(root)
        committed = committed_order(root)
    except (OSError, subprocess.CalledProcessError) as exc:
        print('FAILED: this command needs a git checkout with its full tracked tree. ' + str(exc))
        return 1
    except ValueError as exc:
        print('FAILED: the committed ' + MANIFEST + ' is not usable: ' + str(exc))
        return 1

    if args.write:
        if untracked:
            print('Refusing to write: these shipped files are untracked, so a manifest that')
            print('listed them would fail CI. Run "git add" on them first:')
            for name in untracked:
                print('  ' + name)
            return 1
        try:
            lines, added, removed = regenerate(root, tracked, committed)
        except (OSError, ValueError) as exc:
            print('FAILED: ' + str(exc))
            return 1
        (root / MANIFEST).write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
        for name in added:
            print('added:   ' + name)
        for name in removed:
            print('removed: ' + name)
        if not added and not removed:
            print('order and contents unchanged')

    try:
        entries = read_manifest(root)
    except (OSError, ValueError) as exc:
        print('FAILED: ' + str(exc))
        return 1

    found = problems(root, tracked, untracked, entries)
    unsigned = [] if args.write else signature_problems(root)
    if found:
        print(MANIFEST + ' does not match the tracked source tree:')
        for message in found:
            print('  ' + message)
        print('Run "Verify-Manifest.cmd --write" to regenerate it.')
    if unsigned:
        print('This repository ships ' + apply_update.RELEASE_KEY + ', so ' + MANIFEST
              + ' must carry a matching ' + apply_update.SIGNATURE + ':')
        for message in unsigned:
            print('  ' + message)
    if found or unsigned:
        return 1
    print(f'{MANIFEST} covers all {len(entries)} tracked source files.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
