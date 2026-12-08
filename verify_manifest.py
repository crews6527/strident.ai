"""Verify or regenerate SHA256SUMS.txt against a checkout, or check an installed folder.

    python verify_manifest.py               # report problems, change nothing
    python verify_manifest.py --write       # regenerate in the committed order, then verify
    python verify_manifest.py --installed   # check this folder against the manifest, no git

A git checkout is verified against the file list git tracks: a tracked file that is not
listed, a listed file git does not track, a missing or altered file, and a shipped file that
is not tracked yet are all errors. A tracked file the package cannot ship (a stray archive at
the root, say) is named rather than skipped; only the manifest, its signature and the
repository's own hidden paths (.github, .devcontainer, .gitattributes) are expected outside
the manifest, so a file someone commits cannot sit quietly beside the package.

An installed copy has no git history, so the same command
compares the files in the folder with the shipped SHA256SUMS.txt in both directions: every
listed file must be present and unchanged, and every shipped file present must be listed.
That mode is detected rather than required, so Verify-Manifest.cmd works unchanged in a
customer install.

--write rebuilds the manifest from the tracked list, so it is refused in an installed copy.
The manifest cannot hash itself, so it is excluded. Existing entries keep their committed
order; a newly tracked file is inserted at its sorted position and a file that is no longer
tracked is removed and reported. A shipped file that is not tracked yet is an error: it is
left out of the manifest, so the package would fail its own checksum check.

Once a release key is committed the manifest must also carry a SHA256SUMS.sig that verifies
with one of the trusted keys, so an unsigned release commit cannot pass; --write skips that
check because it has just rewritten the manifest. release_keys.json lists the trusted keys
when more than one is published, so a successor key can ship before it signs a release.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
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


def repository_only(name):
    """Tracked path that belongs to the repository, never to an installed copy.

    CI configuration, editor settings and the root .gitattributes are tracked so the project
    works, not so the package ships them. .gitignore is the deliberate exception and is listed.
    """
    parts = Path(name).parts
    return bool(parts) and parts[0].startswith('.') and not apply_update.source_path_allowed(name)


def manifest_names(tracked):
    """Tracked paths SHA256SUMS.txt is expected to list, in the order given."""
    return [name for name in tracked
            if name not in apply_update.UNHASHED and not repository_only(name)]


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
    for name in sorted(set(manifest_names(tracked)) - listed):
        if apply_update.shipped_file(name):
            found.append('tracked but not listed: ' + name)
        else:
            found.append('tracked but not listed: ' + name
                         + ' (the package does not ship this path; remove it from git)')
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


# An installed folder holds things the package does not ship: git history, the virtual
# environment and caches (all dot folders), plus the app's own working data.
UNSHIPPED_DIRECTORIES = {'__pycache__', 'workspace'}


def present_files(root):
    """Shipped paths that exist in `root`, sorted, for a folder with no git history."""
    root = Path(root)
    found = set()
    for directory, dirs, files in os.walk(root, followlinks=False):
        here = Path(directory)
        dirs[:] = sorted(d for d in dirs
                         if d not in UNSHIPPED_DIRECTORIES and not d.startswith('.'))
        for name in files:
            if name.startswith('.') and here != root:
                continue  # .gitignore is the only shipped file whose name starts with a dot
            relative = (here / name).relative_to(root).as_posix()
            if apply_update.shipped_file(relative):
                found.add(relative)
    return sorted(found)


def installed_problems(root, entries, required=REQUIRED):
    """Every reason the shipped manifest would fail its own check in this folder.

    With no git history the manifest is the only record of what the package ships, so the
    files on disk are compared with it in both directions.
    """
    root = Path(root)
    listed = {name for _, name in entries}
    found = []
    for name in sorted(set(present_files(root)) - listed):
        found.append('present in this folder but not listed: ' + name)
    for expected, name in entries:
        path = root / name
        if not path.is_file():
            found.append('listed but missing from this folder: ' + name)
        elif digest(path) != expected:
            found.append('checksum failed: ' + name)
    for name in required:
        if name not in listed:
            found.append('package is incomplete, missing: ' + name)
    return found


def _git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          capture_output=True).stdout.decode('utf-8')


def is_checkout(root):
    """Whether `root` is itself the top level of a git checkout."""
    try:
        top = _git(root, 'rev-parse', '--show-toplevel').strip()
    except (OSError, subprocess.CalledProcessError):
        return False
    try:
        return Path(top).resolve() == Path(root).resolve()
    except OSError:
        return False


def tracked_files(root):
    """Every path git tracks, including ones this package does not ship.

    Filtering with `shipped()` here would hide such a file from `problems`; the difference
    between this list and the manifest is what gets reported.
    """
    return sorted(n for n in _git(root, 'ls-files', '-z').split('\0') if n)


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
    """Reasons a repository that ships a release key is not correctly signed."""
    root = Path(root)
    set_path = root/apply_update.RELEASE_KEYS
    if not set_path.is_file() and not (root/apply_update.RELEASE_KEY).is_file():
        return []  # nothing is expected until a key is published
    key_file = apply_update.RELEASE_KEYS if set_path.is_file() else apply_update.RELEASE_KEY
    try:
        keys = apply_update.release_keys(root)
        current = apply_update.release_key(root)
    except ValueError as exc:
        return [str(exc)]
    found = []
    if current is not None and current['key_id'] not in {key['key_id'] for key in keys}:
        found.append(apply_update.RELEASE_KEY + " names key '" + current['key_id'] + "', which "
                     + apply_update.RELEASE_KEYS + ' does not list; add it there, or ship the set '
                     'that names it')
    path = root/apply_update.SIGNATURE
    if not path.is_file():
        return found + [key_file + ' is committed but ' + apply_update.SIGNATURE
                        + ' is missing; sign the manifest with Sign-Release.ps1 and commit the signature with it']
    try:
        signature = json.loads(path.read_text(encoding='utf-8'))
        manifest = (root/MANIFEST).read_bytes()
    except (OSError, ValueError) as exc:
        return found + [apply_update.SIGNATURE + ' is not usable: ' + str(exc)]
    if current is not None and isinstance(signature, dict) and signature.get('key_id') != current['key_id']:
        found.append(apply_update.RELEASE_KEY + " names key '" + current['key_id'] + "', but "
                     + apply_update.SIGNATURE + " was made by '" + str(signature.get('key_id')) + "'; "
                     "release_key.json must name the key that currently signs releases, so update it "
                     "with Sign-Release.ps1 and rebuild the manifest")
    if not isinstance(signature, dict) or apply_update.signature_key(manifest, signature, keys) is None:
        found.append(apply_update.SIGNATURE + ' does not verify against ' + key_file
                     + '; the manifest changed after it was signed. Regenerate the manifest, sign it again, '
                     'and commit both')
    return found


SIGNATURE_HEADING = ('This commit ships a release key, so ' + MANIFEST
                     + ' must carry a matching ' + apply_update.SIGNATURE + ':')


def report_signature_problems(root, stream=sys.stdout):
    """Print the release-signature failure block CI uses, and whether there was one.

    Both CI manifest steps print this, so a missing, stale or unusable signature is named
    as the signature problem it is instead of being reported as an out-of-date manifest.
    """
    found = signature_problems(root)
    if not found:
        return False
    print(SIGNATURE_HEADING, file=stream)
    for message in found:
        print('  ' + message, file=stream)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true',
                        help='regenerate SHA256SUMS.txt in the committed order, then verify it')
    parser.add_argument('--installed', action='store_true',
                        help='check this folder against SHA256SUMS.txt without git, as an '
                             'installed copy does')
    args = parser.parse_args(argv)
    root = Path('.')
    checkout = not args.installed and is_checkout(root)

    tracked, untracked, committed = [], [], []
    if checkout:
        try:
            tracked = tracked_files(root)
            untracked = untracked_files(root)
            committed = committed_order(root)
        except (OSError, subprocess.CalledProcessError) as exc:
            print('FAILED: this git checkout could not list its tracked files. ' + str(exc))
            return 1
        except ValueError as exc:
            print('FAILED: the committed ' + MANIFEST + ' is not usable: ' + str(exc))
            return 1
    elif args.write:
        print('FAILED: --write rebuilds the manifest from the file list git tracks, so it needs')
        print('the checkout that owns this folder. In an installed copy ' + MANIFEST + ' ships')
        print('as-is; run "Verify-Manifest.cmd" without arguments to compare the folder with it.')
        return 1

    if args.write:
        if untracked:
            print('Refusing to write: these shipped files are untracked, so a manifest that')
            print('listed them would fail CI. Run "git add" on them first:')
            for name in untracked:
                print('  ' + name)
            return 1
        try:
            lines, added, removed = regenerate(root, shipped(tracked), committed)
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

    if checkout:
        print('Mode: this is a git checkout, so the tracked file list is the reference.')
        found = problems(root, tracked, untracked, entries)
        unsigned = [] if args.write else signature_problems(root)
        advice = 'Run "Verify-Manifest.cmd --write" to regenerate it.'
        covered = f'{MANIFEST} covers all {len(entries)} tracked source files.'
    else:
        print('Mode: installed copy (no git checkout), so ' + MANIFEST
              + ' is compared with the files in this folder.')
        found = installed_problems(root, entries)
        unsigned = signature_problems(root)
        advice = ('Re-extract the verified package into a separate folder; your settings and '
                  'projects are not reset.')
        covered = f'{MANIFEST} covers all {len(entries)} files in this folder.'

    if found:
        print(MANIFEST + ' does not match '
              + ('the tracked source tree:' if checkout else 'the files in this folder:'))
        for message in found:
            print('  ' + message)
        print(advice)
    if unsigned:
        print(SIGNATURE_HEADING.replace('This commit', 'This repository'))
        for message in unsigned:
            print('  ' + message)
    if found or unsigned:
        return 1
    print(covered)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
