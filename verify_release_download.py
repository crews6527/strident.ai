"""Check a downloaded release archive against the SHA256 line in its release tag.

Usage: python verify_release_download.py ARCHIVE TAG [--repo OWNER/NAME]

The release step writes `Package:` and `SHA256:` into the annotated tag, so the tag is the
published statement of what the download is. This reads that message - from the checkout
when one is at hand (`git cat-file tag`), otherwise from GitHub through `gh api` or the
public API - and compares it with the file, so a repacked or truncated archive is refused
before anyone extracts it or runs its installer.

A tag cut before the release step recorded a hash carries no `SHA256:` line; 3.3.44 is one.
For those releases the published hash is the `SHA-256:` line in the release notes, written
from the same archive at publish time, so this falls back to the release body. When neither
the tag nor the notes publish a hash the check is refused rather than guessed.

Exit codes: 0 the file matches, 1 it does not, 2 the check could not be made.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_REPO = 'crews6527/strident.ai'
NETWORK_TIMEOUT = 15
SHA256_LINE = re.compile(r'^SHA-?256:\s*([0-9a-fA-F]{64})\s*$', re.MULTILINE)
PACKAGE_LINE = re.compile(r'^Package:\s*([^\s(]+)', re.MULTILINE)
DOWNLOAD_LINE = re.compile(r'^Download:\s*([^\s(]+)', re.MULTILINE)


class Unavailable(Exception):
    """One source of the tag message could not be read; another may still work."""


def fail(message, status=2):
    print(message, file=sys.stderr)
    raise SystemExit(status)


def checkout_tag_message(tag):
    """The tag message from the repository this is run in, or None when there is none."""
    try:
        result = subprocess.run(['git', 'cat-file', 'tag', tag],
                                capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout


def web_json(path):
    url = 'https://api.github.com/' + path
    try:
        with urllib.request.urlopen(url, timeout=NETWORK_TIMEOUT) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise Unavailable('api.github.com answered HTTP %d for %s' % (error.code, path))
    except (urllib.error.URLError, OSError) as error:
        raise Unavailable('api.github.com could not be reached: %s' % error)


def gh_json(path):
    try:
        result = subprocess.run(['gh', 'api', path], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as error:
        raise Unavailable('gh could not be run: %s' % error)
    if result.returncode != 0:
        raise Unavailable('gh api %s failed: %s'
                          % (path, (result.stderr or result.stdout).strip()))
    try:
        return json.loads(result.stdout)
    except ValueError:
        raise Unavailable('gh api %s returned no JSON' % path)


def read_tag(repo, tag, reader):
    ref = reader('repos/%s/git/refs/tags/%s' % (repo, tag))
    target = ref.get('object') or {}
    if target.get('type') != 'tag':
        fail('The tag %s in %s is not an annotated tag, so it carries no message with a hash.'
             % (tag, repo))
    annotated = reader('repos/%s/git/tags/%s' % (repo, target.get('sha')))
    return annotated.get('message') or ''


def tag_message(repo, tag):
    message = checkout_tag_message(tag)
    if message is not None:
        return message, 'the tag in this repository'
    problems = []
    for reader, source in ((web_json, 'GitHub (api.github.com)'),
                           (gh_json, 'gh, signed in to GitHub')):
        try:
            return read_tag(repo, tag, reader), source
        except Unavailable as error:
            problems.append(str(error))
    fail('Could not read the message of tag %s in %s:\n  %s\n'
         'Check the tag name. A private repository can only be read by a signed-in account: '
         'run gh auth login, or run this inside a clone that has the tag.'
         % (tag, repo, '\n  '.join(problems)))


def release_notes(repo, tag):
    """The published release notes for tag, and where they were read, or why not.

    Returns (body, source, problems). body is None only when no reader could answer, and
    problems then says what each of them reported. An empty body means the release exists
    and publishes no notes.
    """
    problems = []
    for reader, source in ((web_json, 'GitHub (api.github.com)'),
                           (gh_json, 'gh, signed in to GitHub')):
        try:
            release = reader('repos/%s/releases/tags/%s' % (repo, tag))
            return release.get('body') or '', source, []
        except Unavailable as error:
            problems.append(str(error))
    return None, None, problems


def file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Check a downloaded Strident release archive against the SHA256 line '
                    'in its release tag.')
    parser.add_argument('archive', metavar='ARCHIVE', help='the downloaded .zip')
    parser.add_argument('tag', metavar='TAG', help='the release tag, for example v3.3.44')
    parser.add_argument('--repo', default=DEFAULT_REPO, metavar='OWNER/NAME',
                        help='repository that holds the tag (default: %(default)s)')
    options = parser.parse_args(argv)

    archive = Path(options.archive)
    if not archive.is_file():
        fail('No file at %s. Pass the downloaded .zip as the first argument, the tag as the '
             'second.' % archive)

    message, tag_source = tag_message(options.repo, options.tag)
    source = tag_source
    origin = 'the tag'
    notes = None
    published = SHA256_LINE.search(message)
    if not published:
        notes, notes_source, problems = release_notes(options.repo, options.tag)
        if notes is None:
            fail('The tag %s has no SHA256 line (read from %s), and its release notes could '
                 'not be read:\n  %s\n\nDo not install %s on that basis: ask the publisher '
                 'for the expected SHA-256, or use a version whose tag or release notes name '
                 'their archive.\n\nMessage the tag carries:\n%s'
                 % (options.tag, tag_source, '\n  '.join(problems), archive.name,
                    message.strip() or '(empty)'))
        origin = 'the release notes'
        source = notes_source
        published = SHA256_LINE.search(notes)
        if not published:
            fail('The tag %s has no SHA256 line (read from %s), and the release notes publish '
                 'none either, so there is no published hash to check %s against. Do not '
                 'install it on that basis: ask the publisher for the expected SHA-256, or use '
                 'a version whose tag or release notes name their archive.\n\n'
                 'Message the tag carries:\n%s\n\nThe release notes say:\n%s'
                 % (options.tag, tag_source, archive.name, message.strip() or '(empty)',
                    notes.strip() or '(empty)'))
    expected = published.group(1).lower()
    actual = file_digest(archive)

    if actual == expected:
        print('OK: %s is the archive %s names.' % (archive.name, options.tag))
        print('SHA256: ' + actual)
        print('Hash read from %s.' % source)
        if notes is not None:
            print('The tag %s carries no SHA256 line, so this hash is the one in the release '
                  'notes.' % options.tag)
        print('Extract the whole archive and follow START-HERE.txt inside it. This checks the '
              'download against the published release; it does not verify the tag\'s signature.')
        return 0

    package = PACKAGE_LINE.search(message) or (DOWNLOAD_LINE.search(notes) if notes else None)
    name = package.group(1) if package else archive.name
    print('REFUSED: this file is not the archive %s %s.'
          % (origin, 'names' if origin == 'the tag' else 'name'), file=sys.stderr)
    print('  tag:             %s' % options.tag, file=sys.stderr)
    print('  expected SHA256: %s  (from %s, read from %s)'
          % (expected, origin, source), file=sys.stderr)
    print('  actual   SHA256: %s  (%s)' % (actual, archive.name), file=sys.stderr)
    if name != archive.name:
        print('  the release names %s, and this file is %s' % (name, archive.name),
          file=sys.stderr)
    print('''
Do not extract it and do not run anything from it - not Install-Strident.cmd, not
Launch-Strident.cmd, not a repair script. A repacked, truncated or edited archive can carry
anything, and a SHA256SUMS.txt inside the folder cannot settle this: that file arrived in the
same download.

What to do:
  1. Delete this file.
  2. Download %s again from
     https://github.com/%s/releases/download/%s/%s
     (release page https://github.com/%s/releases/tag/%s) and run this check on the new file.
  3. If a fresh download still prints both hashes above, do not install it. Send the tag, both
     hashes and where it came from to the publisher: the published asset itself is wrong.
''' % (name, options.repo, options.tag, name, options.repo, options.tag), file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
