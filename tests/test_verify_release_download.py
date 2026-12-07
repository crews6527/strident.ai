"""A download that is not the archive the tag hashes is refused, with what to do said plainly.

The tag is a real annotated tag in a scratch repository, so the checker reads it with
`git cat-file tag` and the test needs no network.
"""
import hashlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT/'verify_release_download.py'
TAG = 'v9.9.9'
NAME = 'strident-ai-9.9.9.zip'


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

    def check(self, archive, tag=TAG):
        return subprocess.run([sys.executable, str(CHECKER), str(archive), tag],
                              cwd=self.repository, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=60)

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

    def test_a_tag_without_a_hash_says_so_instead_of_installing(self):
        self.tag('v9.9.8', None)
        result = self.check(self.archive, 'v9.9.8')
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertIn('v9.9.8 has no SHA256 line', output)
        self.assertIn('ask the publisher', output)

    def test_a_missing_file_is_named(self):
        result = self.check(self.root/'absent.zip')
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, output)
        self.assertIn('No file at', output)


if __name__ == '__main__':
    unittest.main()
