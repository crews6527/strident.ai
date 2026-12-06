import hashlib
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from child_env import run_child

POWERSHELL = shutil.which('powershell.exe') or shutil.which('powershell') or shutil.which('pwsh')
ROOT = Path(__file__).resolve().parent.parent


def git(cwd, *args):
    result = run_child(['git', *args], cwd=cwd, timeout=60)
    if result.returncode != 0:
        raise AssertionError('git ' + ' '.join(args) + ' failed: ' + (result.stderr or result.stdout))
    return result.stdout.strip()


@unittest.skipUnless(sys.platform == 'win32' and POWERSHELL,
                     'Windows PowerShell is required to run the release-tag script')
class FetchedReleaseCommitTests(unittest.TestCase):
    def test_fetch_retry_in_an_installed_copy_finds_the_new_release_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            remote = root / 'remote.git'
            seed = root / 'seed'
            installed = root / 'installed'
            git(root, 'init', '--bare', str(remote))
            git(root, '--git-dir', str(remote), 'symbolic-ref', 'HEAD', 'refs/heads/strident.ai')
            git(root, 'init', str(seed))
            git(seed, 'config', 'user.name', 'Release Test')
            git(seed, 'config', 'user.email', 'release@example.invalid')
            git(seed, 'checkout', '-b', 'strident.ai')
            version_file = seed / 'pcs_agent' / '__init__.py'
            version_file.parent.mkdir(parents=True)
            version_file.write_text('__version__ = "3.3.30"\n', encoding='utf-8')
            (seed / 'SHA256SUMS.txt').write_text('0' * 64 + '  pcs_agent/__init__.py\n', encoding='utf-8')
            git(seed, 'add', '.')
            git(seed, 'commit', '-m', '3.3.30')
            first = git(seed, 'rev-parse', 'HEAD')
            git(seed, 'remote', 'add', 'origin', str(remote))
            git(seed, 'push', 'origin', 'strident.ai')
            version_file.write_text('__version__ = "3.3.31"\n', encoding='utf-8')
            git(seed, 'add', 'pcs_agent/__init__.py')
            git(seed, 'commit', '-m', '3.3.31')
            release = git(seed, 'rev-parse', 'HEAD')
            git(seed, 'push', 'origin', 'strident.ai')
            # The installed copy's shape: the working files report the new version, HEAD and the
            # remote-tracking ref still point at the old commit, and the release commit exists
            # only on origin. Only the script's own fetch can make it visible.
            git(seed, 'reset', '--mixed', first)
            shutil.copytree(seed, installed)
            git(installed, 'update-ref', 'refs/remotes/origin/strident.ai', first)
            embedded = installed / 'Tag-Strident-Release.ps1'
            shutil.copy2(ROOT / 'Tag-Strident-Release.ps1', embedded)
            command = [POWERSHELL, '-NoProfile']
            if sys.platform == 'win32':
                command += ['-ExecutionPolicy', 'Bypass']
            command += ['-File', str(embedded)]
            result = run_child(command, cwd=installed, encoding='utf-8', errors='replace',
                               timeout=120)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.assertIn('fetching origin', output)
            self.assertIn('Pushed v3.3.31', output)
            self.assertIn(release, output)
            self.assertEqual(git(root, '--git-dir', str(remote), 'rev-parse', 'v3.3.31^{commit}'), release)

            # The archive is the download, so the tag has to name its bytes, not just the
            # source tree the manifest covers.
            archive = installed / 'dist' / 'strident-ai-3.3.31.zip'
            self.assertTrue(archive.is_file(), output)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertIn('SHA256: ' + digest, output)
            self.assertEqual(archive.with_name(archive.name + '.sha256').read_text(encoding='utf-8'),
                             digest + '  strident-ai-3.3.31.zip\n')
            tag_message = git(root, '--git-dir', str(remote), 'cat-file', 'tag', 'v3.3.31')
            self.assertIn('Package: strident-ai-3.3.31.zip', tag_message)
            self.assertIn('SHA256: ' + digest, tag_message)
            with zipfile.ZipFile(archive) as package:
                self.assertIn('strident-ai-3.3.31/pcs_agent/__init__.py', package.namelist())


if __name__ == '__main__':
    unittest.main()
