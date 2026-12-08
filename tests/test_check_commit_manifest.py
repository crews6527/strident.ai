import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apply_update
import check_commit_manifest
from child_env import run_child

FAKE_KEY = {'algorithm': 'rsa-sha256', 'key_id': 'test-key', 'n': 'f' * 512, 'e': 65537}


class StagedManifestTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git('init', '--quiet')
        self.git('config', 'user.name', 'Manifest Test')
        self.git('config', 'user.email', 'manifest@example.invalid')

    def git(self, *arguments):
        result = run_child(['git', *arguments], cwd=self.root, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result.stdout

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def write_manifest(self, *names):
        lines = [hashlib.sha256((self.root / name).read_bytes()).hexdigest() + '  ' + name
                 for name in names]
        self.write(check_commit_manifest.MANIFEST, '\n'.join(lines) + '\n')

    def stage(self):
        self.git('add', '-A')

    def sign_with(self):
        """A committed key with a signature that cannot verify, as an unsigned tree looks."""
        self.write(check_commit_manifest.RELEASE_KEY, json.dumps(FAKE_KEY))
        self.write_manifest('main.py', check_commit_manifest.RELEASE_KEY)
        self.write(check_commit_manifest.SIGNATURE, json.dumps({
            'algorithm': 'rsa-sha256', 'key_id': 'test-key',
            'signature': base64.b64encode(b'\x01' * 256).decode('ascii')}))

    def test_a_staged_tree_that_matches_its_manifest_passes(self):
        self.write('main.py', 'print(1)\n')
        self.write_manifest('main.py')
        self.stage()
        self.assertEqual(check_commit_manifest.staged_problems(self.root), [])

    def test_a_hashed_file_changed_after_the_manifest_was_written_is_refused(self):
        self.write('main.py', 'print(1)\n')
        self.write_manifest('main.py')
        self.write('main.py', 'print(2)\n')
        self.stage()
        self.assertEqual(check_commit_manifest.staged_problems(self.root), [
            'changed in this commit but SHA256SUMS.txt still records the old checksum: main.py'])

    def test_a_new_staged_file_the_manifest_does_not_list_is_refused(self):
        self.write('main.py', 'print(1)\n')
        self.write_manifest('main.py')
        self.write('docs/notes.md', '# notes\n')
        self.stage()
        self.assertEqual(check_commit_manifest.staged_problems(self.root), [
            'tracked in this commit but not listed: docs/notes.md'])

    def test_a_commit_that_removes_the_manifest_is_refused(self):
        self.write('main.py', 'print(1)\n')
        self.write_manifest('main.py')
        self.stage()
        self.git('commit', '--quiet', '-m', 'baseline')
        self.git('rm', '--quiet', '--cached', check_commit_manifest.MANIFEST)
        found = check_commit_manifest.staged_problems(self.root)
        self.assertEqual(len(found), 1)
        self.assertIn('this commit removes it', found[0])

    def test_a_regenerated_manifest_without_a_new_signature_is_refused(self):
        self.write('main.py', 'print(1)\n')
        self.sign_with()
        self.stage()
        self.assertEqual(check_commit_manifest.staged_problems(self.root), [
            'SHA256SUMS.sig does not verify against release_key.json; the manifest changed after it '
            'was signed. Regenerate the manifest, sign it again, and commit both'])

    def test_a_staged_key_set_without_a_signature_is_refused(self):
        self.write('main.py', 'print(1)\n')
        self.write(check_commit_manifest.RELEASE_KEYS, json.dumps({'keys': [FAKE_KEY]}))
        self.write_manifest('main.py', check_commit_manifest.RELEASE_KEYS)
        self.stage()
        self.assertEqual(check_commit_manifest.staged_problems(self.root), [
            'release_keys.json is staged but SHA256SUMS.sig is not; sign the manifest with '
            'Sign-Release.ps1 and stage the signature with it'])

    def test_a_signature_that_verifies_against_the_staged_manifest_passes(self):
        self.write('main.py', 'print(1)\n')
        self.sign_with()
        self.stage()
        with mock.patch.object(apply_update, 'signature_ok', return_value=True) as verifies:
            self.assertEqual(check_commit_manifest.staged_problems(self.root), [])
        self.assertEqual(verifies.call_args.args[0],
                         (self.root / check_commit_manifest.MANIFEST).read_bytes())

    def test_a_repository_without_a_manifest_is_left_alone(self):
        self.write('main.py', 'print(1)\n')
        self.stage()
        self.assertEqual(check_commit_manifest.staged_problems(self.root), [])

    def test_main_refuses_a_stale_manifest_and_names_the_commands(self):
        self.write('main.py', 'print(1)\n')
        self.write_manifest('main.py')
        self.write('main.py', 'print(2)\n')
        self.stage()
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(check_commit_manifest.main([]), 1)
        output = stream.getvalue()
        self.assertIn('The commit was refused', output)
        self.assertIn('changed in this commit', output)
        self.assertIn('Verify-Manifest.cmd --write', output)
        self.assertIn('git add SHA256SUMS.txt SHA256SUMS.sig', output)

    def test_main_passes_a_tree_that_matches_its_manifest(self):
        self.write('main.py', 'print(1)\n')
        self.write_manifest('main.py')
        self.stage()
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(check_commit_manifest.main([]), 0)
        self.assertIn('describes the staged tree', stream.getvalue())


if __name__ == '__main__':
    unittest.main()
