"""Refuse a commit whose staged files do not match the manifest it carries.

    python check_commit_manifest.py        # check the staged tree, change nothing

CI checks SHA256SUMS.txt after a push, so by then a commit that edited a hashed file
without regenerating the manifest, or regenerated it without signing it again, has
already reached the remote and failed there. Run as a pre-commit hook this compares the
tree that is about to be committed with the manifest in that same tree, and refuses the
commit naming the files that disagree.

The comparison is against the index rather than the working tree, so a file that was
staged and then edited again in the editor cannot slip past: what is checked is the
exact bytes the commit would record. `Enable-Commit-Check.cmd` installs the hook once
per clone; `git commit --no-verify` skips it, and CI still checks what lands. A
repository that has never had a SHA256SUMS.txt (another project sharing this tool) is
left alone rather than refused on every commit.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import apply_update
import verify_manifest

MANIFEST = verify_manifest.MANIFEST
SIGNATURE = apply_update.SIGNATURE
RELEASE_KEY = apply_update.RELEASE_KEY

# A pre-commit hook can run inside another repository's environment, or with git
# configuration injected through GIT_CONFIG_*, and GIT_DIR would then point this
# check at the wrong tree. The hook decides which repository it is in from its folder.
UNWANTED_GIT_VARIABLES = (
    'GIT_DIR',
    'GIT_WORK_TREE',
    'GIT_INDEX_FILE',
    'GIT_OBJECT_DIRECTORY',
    'GIT_ALTERNATE_OBJECT_DIRECTORIES',
    'GIT_COMMON_DIR',
    'GIT_NAMESPACE',
    'GIT_PREFIX',
)


def git_environment():
    return {name: value for name, value in os.environ.items()
            if name not in UNWANTED_GIT_VARIABLES and not name.startswith('GIT_CONFIG')}


def git(root, *arguments, input_bytes=None):
    """Run git in `root` with the repository pointers of this process removed."""
    return subprocess.run(['git', '-C', str(root), *arguments], input=input_bytes,
                          capture_output=True, env=git_environment())


def index_paths(root):
    """Every path the index records, sorted."""
    result = git(root, 'ls-files', '-z')
    if result.returncode != 0:
        raise ValueError(result.stderr.decode('utf-8', 'replace').strip() or 'git ls-files failed')
    return sorted(name for name in result.stdout.decode('utf-8').split('\0') if name)


def staged_blobs(root, names):
    """The staged bytes of each path, or None where the index has no such entry.

    One `git cat-file --batch` for the whole tree: a process per file would make every
    commit pay for 150 of them.
    """
    if not names:
        return {}
    request = b''.join(b':' + name.encode('utf-8') + b'\n' for name in names)
    result = git(root, 'cat-file', '--batch', input_bytes=request)
    if result.returncode != 0:
        raise ValueError(result.stderr.decode('utf-8', 'replace').strip() or 'git cat-file failed')
    output, position, blobs = result.stdout, 0, {}
    for name in names:
        newline = output.index(b'\n', position)
        header = output[position:newline].split(b' ')
        position = newline + 1
        if len(header) < 3:
            blobs[name] = None  # "<path> missing" or "<path> ambiguous"
            continue
        size = int(header[2])
        blobs[name] = output[position:position + size]
        position += size + 1
    return blobs


def in_head(root, name):
    """Whether the commit at HEAD records `name`."""
    return git(root, 'rev-parse', '--verify', '--quiet', 'HEAD:' + name).returncode == 0


def staged_key(key_bytes):
    """The public key `apply_update` would read, built from staged bytes.

    apply_update.release_key validates the shipped file; a temporary folder lets that
    validation run on the bytes the commit records rather than on the working copy.
    """
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / RELEASE_KEY).write_bytes(key_bytes)
        return apply_update.release_key(Path(folder))


def signature_problems(root, blobs, manifest):
    """Reasons the staged tree ships a key without a signature over its own manifest."""
    key_bytes = blobs.get(RELEASE_KEY)
    if key_bytes is None:
        if in_head(root, RELEASE_KEY):
            return [RELEASE_KEY + ' is tracked but this commit removes it; a release key can only be '
                    'replaced, not withdrawn, so restore it and regenerate the manifest']
        return []
    try:
        key = staged_key(key_bytes)
    except ValueError as exc:
        return [str(exc)]
    signature_bytes = blobs.get(SIGNATURE)
    if signature_bytes is None:
        return [RELEASE_KEY + ' is staged but ' + SIGNATURE + ' is not; sign the manifest with '
                'Sign-Release.ps1 and stage the signature with it']
    try:
        signature = json.loads(signature_bytes.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as exc:
        return [SIGNATURE + ' is not usable: ' + str(exc)]
    if not isinstance(signature, dict) or not apply_update.signature_ok(manifest, signature, key):
        return [SIGNATURE + ' does not verify against ' + RELEASE_KEY + '; the manifest changed after '
                'it was signed. Regenerate the manifest, sign it again, and commit both']
    return []


def staged_problems(root=Path('.')):
    """Every reason the manifest or its signature does not match the staged tree."""
    root = Path(root)
    paths = index_paths(root)
    blobs = staged_blobs(root, sorted(set(paths) | {MANIFEST, SIGNATURE, RELEASE_KEY}))
    manifest = blobs.get(MANIFEST)
    if manifest is None:
        if in_head(root, MANIFEST):
            return [MANIFEST + ' is tracked but this commit removes it; restore it and regenerate it']
        return []
    try:
        entries = verify_manifest.parse(manifest.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as exc:
        return [MANIFEST + ' is not usable: ' + str(exc)]

    listed = {name: digest for digest, name in entries}
    expected = verify_manifest.manifest_names(paths)
    found = []
    for name in sorted(set(expected) - set(listed)):
        found.append('tracked in this commit but not listed: ' + name)
    for name in sorted(set(listed) - set(expected)):
        found.append('listed but not tracked in this commit: ' + name)
    for name in sorted(set(expected) & set(listed)):
        staged = blobs.get(name)
        if staged is None:
            continue
        if hashlib.sha256(staged).hexdigest() != listed[name]:
            found.append('changed in this commit but ' + MANIFEST
                         + ' still records the old checksum: ' + name)
    found.extend(signature_problems(root, blobs, manifest))
    return found


def main(argv=None):
    if not verify_manifest.is_checkout(Path('.')):
        print('FAILED: this check compares a commit with ' + MANIFEST + ', so it needs the git '
              'checkout that owns this folder.')
        return 1
    try:
        found = staged_problems(Path('.'))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print('FAILED: the staged tree could not be read. ' + str(exc))
        return 1
    if found:
        print('The commit was refused: ' + MANIFEST + ' does not describe the files staged in it.')
        for message in found:
            print('  ' + message)
        print('Regenerate the manifest and sign it again, then stage both:')
        print('  .\\Verify-Manifest.cmd --write')
        print('  .\\Sign-Release.ps1')
        print('  .\\Sign-Release.ps1 -Verify')
        print('  git add ' + MANIFEST + ' ' + SIGNATURE)
        print('"git commit --no-verify" skips this check; CI checks the pushed tree anyway.')
        return 1
    signed = RELEASE_KEY in index_paths(Path('.'))
    print('Release manifest: ' + MANIFEST + ' describes the staged tree'
          + (' and verifies against ' + RELEASE_KEY + '.' if signed else '.'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
