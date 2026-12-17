"""A download that is not the archive the release names is refused, with what to do said plainly.

Most cases run the checker as a subprocess against a real annotated tag in a scratch
repository, so no network is touched. The tag-only fallback to the release notes is exercised
in process with the GitHub reader replaced, because the notes live on GitHub and the check
must not depend on it being reachable.
"""
import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import verify_release_download as checker  # noqa: E402

CHECKER = ROOT/'verify_release_download.py'
TAG = 'v9.9.9'
NAME = 'strident-ai-9.9.9.zip'
NOTES_SOURCE = 'GitHub (api.github.com)'


def git(cwd, *args):
    result = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise AssertionError('git ' + ' '.join(args) + ' failed: ' + (result.stderr or result.stdout))
    return result.stdout.strip()


def build_zip(path, extra=None):
    with zipfile.ZipFile(path, 'w') as package:
        package.writestr('strident-ai-9.9.9/START-HERE.txt', 'Strident 9.9.9\n')
        if extra:
            package.writestr(extra, 'added after the release\n')
    return path


class ReleaseDownloadCheckTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.repository = self.root/'repository'
        self.repository.mkdir()
        git(self.repository, 'init')
        git(self.repository, 'config', 'user.name', 'Release Test')
        git(self.repository, 'config', 'user.email', 'release@example.invalid')
        git(self.repository, 'commit', '--allow-empty', '-m', 'release')
        self.archive = build_zip(self.root/NAME)
        self.digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        self.tag(TAG, self.digest)

    def tearDown(self):
        self.temporary.cleanup()

    def tag(self, name, digest):
        lines = ['Strident.AI 9.9.9', '', 'Package: %s (git archive of abc)' % NAME]
        if digest:
            lines.append('SHA256: ' + digest)
        message = self.root/('tag-' + name + '.txt')
        message.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        git(self.repository, 'tag', '-a', name, '-F', str(message))

    def notes(self, digest=None, name=NAME):
        lines = ['Strident.AI 9.9.9 desktop release.', '', 'Download: ' + name]
        if digest:
            lines.append('SHA-256: ' + digest)
        return '\n'.join(lines) + '\n'

    def check(self, archive, tag=TAG):
        return subprocess.run([sys.executable, str(CHECKER), str(archive), tag],
                              cwd=self.repository, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=60)

    def check_with_notes(self, answer, tag='v9.9.7'):
        """Run main() with the release-notes reader replaced by answer: (body, source, problems)."""
        original = checker.release_notes
        checker.release_notes = lambda repo, name: answer
        stdout, stderr = io.StringIO(), io.StringIO()
        previous = os.getcwd()
        os.chdir(self.repository)
        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    status = checker.main([str(self.archive), tag])
                except SystemExit as exit:
                    status = exit.code
        finally:
            os.chdir(previous)
            checker.release_notes = original
        return status, stdout.getvalue() + stderr.getvalue()

    def test_the_released_archive_is_accepted(self):
        result = self.check(self.archive)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn('OK: ' + NAME + ' is the archive ' + TAG + ' names.', output)
        self.assertIn('SHA256: ' + self.digest, output)

    def test_a_repacked_archive_is_refused_with_what_to_do(self):
        repacked = build_zip(self.root/'repacked.zip', extra='strident-ai-9.9.9/extra.txt')
        result = self.check(repacked)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output)
        self.assertIn('REFUSED: this file is not the archive the tag names.', output)
        self.assertIn('expected SHA256: ' + self.digest, output)
        self.assertIn('actual   SHA256: ' + hashlib.sha256(repacked.read_bytes()).hexdigest(), output)
        self.assertIn('Do not extract it', output)
        self.assertIn('not Install-Strident.cmd', output)
        self.assertIn('cannot settle this', output)
        self.assertIn('1. Delete this file.', output)
        self.assertIn('releases/download/' + TAG + '/' + NAME, output)
        self.assertIn('do not install it', output)

    def test_a_truncated_download_is_refused(self):
        truncated = self.root/'truncated.zip'
        truncated.write_bytes(self.archive.read_bytes()[:len(self.archive.read_bytes())//2])
        result = self.check(truncated)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output)
        self.assertIn('REFUSED', output)
        self.assertIn('actual   SHA256: ' + hashlib.sha256(truncated.read_bytes()).hexdigest(), output)
        self.assertIn('truncated', output)
        self.assertIn('Download ' + NAME + ' again', output)

    def test_a_tag_without_a_hash_falls_back_to_the_release_notes(self):
        self.tag('v9.9.7', None)
        status, output = self.check_with_notes(
            (self.notes(self.digest), NOTES_SOURCE, []))
        self.assertEqual(status, 0, output)
        self.assertIn('OK: ' + NAME + ' is the archive v9.9.7 names.', output)
        self.assertIn('SHA256: ' + self.digest, output)
        self.assertIn('Hash read from ' + NOTES_SOURCE, output)
        self.assertIn('The tag v9.9.7 carries no SHA256 line, so this hash is the one in the '
                      'release notes.', output)

    def test_release_notes_that_hash_different_bytes_are_refused(self):
        self.tag('v9.9.7', None)
        other = '1' * 64
        status, output = self.check_with_notes((self.notes(other), NOTES_SOURCE, []))
        self.assertEqual(status, 1, output)
        self.assertIn('REFUSED: this file is not the archive the release notes name.', output)
        self.assertIn('expected SHA256: %s  (from the release notes, read from %s)'
                      % (other, NOTES_SOURCE), output)
        self.assertIn('actual   SHA256: ' + self.digest, output)
        self.assertIn('releases/download/v9.9.7/' + NAME, output)
        self.assertIn('1. Delete this file.', output)

    def test_neither_the_tag_nor_the_notes_publish_a_hash(self):
        self.tag('v9.9.7', None)
        status, output = self.check_with_notes((self.notes(None), NOTES_SOURCE, []))
        self.assertEqual(status, 2, output)
        self.assertIn('v9.9.7 has no SHA256 line', output)
        self.assertIn('the release notes publish none either', output)
        self.assertIn('ask the publisher', output)
        self.assertIn('The release notes say:', output)
        self.assertIn('Download: ' + NAME, output)

    def test_unreadable_notes_do_not_stand_in_for_a_hash(self):
        self.tag('v9.9.7', None)
        problems = ['api.github.com answered HTTP 404 for repos/x/y/releases/tags/v9.9.7',
                    'gh api repos/x/y/releases/tags/v9.9.7 failed: HTTP 404']
        status, output = self.check_with_notes((None, None, problems))
        self.assertEqual(status, 2, output)
        self.assertIn('release notes could not be read', output)
        self.assertIn('api.github.com answered HTTP 404', output)
        self.assertIn('gh api repos/x/y/releases/tags/v9.9.7 failed', output)
        self.assertIn('ask the publisher', output)
        self.assertIn('Message the tag carries:', output)

    def test_a_missing_file_is_named(self):
        result = self.check(self.root/'absent.zip')
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertIn('No file at', output)


if __name__ == '__main__':
    unittest.main()
