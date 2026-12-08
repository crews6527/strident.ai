"""Refuse a commit whose staged files do not match the manifest it carries.

    python check_commit_manifest.py        # check the staged tree, change nothing

CI checks SHA256SUMS.txt after a push, so by then a commit that edited a hashed file
without regenerating the manifest, or regenerated it without signing it again, has
already reached the remote and failed there. Run as a pre-commit hook this compares the
tree that is about to be committed with the manifest in that same tree, and refuses the
commit naming the files that disagree.

The comparison is against the index rather than the working tree, so a file that was
staged and then edited again in the editor cannot slip past: what is checked is the
exact bytes the commit would record. The index is written into a temporary folder and
verify_manifest checks that folder - the names it lists, the files it finds and the
signature over it - so this file holds no listing or checksum logic of its own, only the
wording a refused commit uses. `Enable-Commit-Check.cmd` installs the hook once per
clone; `git commit --no-verify` skips it, and CI still checks what lands. A repository
that has never had a SHA256SUMS.txt (another project sharing this tool) is left alone
rather than refused on every commit.
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import apply_update
import verify_manifest

MANIFEST = verify_manifest.MANIFEST
SIGNATURE = apply_update.SIGNATURE
RELEASE_KEY = apply_update.RELEASE_KEY
RELEASE_KEYS = apply_update.RELEASE_KEYS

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

# verify_manifest words its findings for the checkout it checks; a refused commit says
# which side of the commit the file is on.
COMMIT_WORDING = (
    ('tracked but not listed: ', 'tracked in this commit but not listed: '),
    ('listed but not tracked: ', 'listed but not tracked in this commit: '),
    ('checksum failed: ',
     'changed in this commit but ' + MANIFEST + ' still records the old checksum: '),
)


def git_environment():
    return {name: value for name, value in os.environ.items()
            if name not in UNWANTED_GIT_VARIABLES and not name.startswith('GIT_CONFIG')}


def git(root, *arguments):
    """Run git in `root` with the repository pointers of this process removed."""
    return subprocess.run(['git', '-C', str(root), *arguments],
                          capture_output=True, env=git_environment())


def git_output(root, *arguments):
    """The stdout of a git command, or the reason it could not be read."""
    result = git(root, *arguments)
    if result.returncode != 0:
        raise ValueError(result.stderr.decode('utf-8', 'replace').strip()
                         or 'git ' + arguments[0] + ' failed')
    return result.stdout


def index_paths(root):
    """Every path the index records, sorted."""
    return sorted(name for name in
                  git_output(root, 'ls-files', '-z').decode('utf-8').split('\0') if name)


def in_head(root, name):
    """Whether the commit at HEAD records `name`."""
    return git(root, 'rev-parse', '--verify', '--quiet', 'HEAD:' + name).returncode == 0


def materialise(root, folder):
    """Write the staged index into `folder`, byte for byte.

    `git archive` copies the blobs in the tree as they are stored, where a checkout would
    run filters and line-ending conversion over them; the commit records the stored bytes,
    so those are what the manifest has to describe.
    """
    tree = git_output(root, 'write-tree').decode('ascii').strip()
    archive = git_output(root, 'archive', '--format=tar', tree)
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
        tar.extractall(folder, filter='data')


def commit_wording(message):
    """A verify_manifest finding, restated for the commit that is being refused."""
    for report, commit in COMMIT_WORDING:
        if message.startswith(report):
            # A tracked path the package cannot ship carries advice for the checkout; in a
            # commit the same path is simply one the manifest does not list.
            return commit + message[len(report):].split(' (', 1)[0]
    return message


def staged_signature_problems(staged):
    """Reasons a commit that stages a release key is not signed over its own manifest."""
    staged_keys = [name for name in (RELEASE_KEY, RELEASE_KEYS) if (staged / name).is_file()]
    if staged_keys and not (staged / SIGNATURE).is_file():
        return [staged_keys[0] + ' is staged but ' + SIGNATURE + ' is not; sign the manifest with '
                'Sign-Release.ps1 and stage the signature with it']
    return verify_manifest.signature_problems(staged)


def staged_problems(root=Path('.')):
    """Every reason the manifest or its signature does not match the staged tree."""
    root = Path(root)
    tracked = index_paths(root)
    if MANIFEST not in tracked:
        if in_head(root, MANIFEST):
            return [MANIFEST + ' is tracked but this commit removes it; restore it and regenerate it']
        return []  # nothing is expected until the repository carries a manifest
    with tempfile.TemporaryDirectory(prefix='strident-staged-') as folder:
        staged = Path(folder)
        materialise(root, staged)
        try:
            entries = verify_manifest.read_manifest(staged)
        except (UnicodeDecodeError, ValueError) as exc:
            return [MANIFEST + ' is not usable: ' + str(exc)]
        found = [commit_wording(message) for message in
                 verify_manifest.problems(staged, tracked, (), entries, required=())]
        for name in (RELEASE_KEY, RELEASE_KEYS):
            if name not in tracked and in_head(root, name):
                found.append(name + ' is tracked but this commit removes it; a release key can '
                             'only be replaced, not withdrawn, so restore it and regenerate the manifest')
        found.extend(staged_signature_problems(staged))
        return found


def main(argv=None):
    if not verify_manifest.is_checkout(Path('.')):
        print('FAILED: this check compares a commit with ' + MANIFEST + ', so it needs the git '
              'checkout that owns this folder.')
        return 1
    try:
        found = staged_problems(Path('.'))
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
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
    signed = any(name in index_paths(Path('.')) for name in (RELEASE_KEY, RELEASE_KEYS))
    print('Release manifest: ' + MANIFEST + ' describes the staged tree'
          + (' and verifies against a published release key.' if signed else '.'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
