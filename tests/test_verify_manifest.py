from contextlib import redirect_stdout
import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import verify_manifest


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ManifestToolTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def make(self, *names):
        for name in names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name + '\n', encoding='utf-8')
        return sorted(names)

    def test_parse_rejects_duplicates_short_digests_and_escaping_paths(self):
        good = sha(self.root / self.make('a.md')[0])
        self.assertEqual(verify_manifest.parse(f'{good}  a.md\n'), [(good, 'a.md')])
        with self.assertRaises(ValueError):
            verify_manifest.parse(f'{good}  a.md\n{good}  a.md\n')
        with self.assertRaises(ValueError):
            verify_manifest.parse('abc  a.md\n')
        with self.assertRaises(ValueError):
            verify_manifest.parse(f'{good}  ../escape.md\n')
        with self.assertRaises(ValueError):
            verify_manifest.parse(f'{good}  SHA256SUMS.txt\n')

    def test_regenerate_keeps_committed_order_and_inserts_new_names(self):
        tracked = self.make('a.md', 'b.md', 'c.md', 'd.md')
        lines, added, removed = verify_manifest.regenerate(self.root, tracked, ['a.md', 'c.md'])
        self.assertEqual([line.split('  ', 1)[1] for line in lines], ['a.md', 'b.md', 'c.md', 'd.md'])
        self.assertEqual(added, ['b.md', 'd.md'])
        self.assertEqual(removed, [])
        self.assertEqual(lines[0], sha(self.root / 'a.md') + '  a.md')

    def test_regenerate_reports_a_file_that_is_no_longer_tracked(self):
        tracked = self.make('a.md')
        lines, added, removed = verify_manifest.regenerate(self.root, tracked, ['a.md', 'gone.md'])
        self.assertEqual([line.split('  ', 1)[1] for line in lines], ['a.md'])
        self.assertEqual((added, removed), ([], ['gone.md']))

    def test_problems_names_missing_extra_and_failed_checksums(self):
        tracked = self.make('a.md', 'b.md')
        entries = [('0' * 64, 'a.md'), (sha(self.root / 'b.md'), 'c.md')]
        found = verify_manifest.problems(self.root, tracked, [], entries, required=())
        self.assertIn('tracked but not listed: b.md', found)
        self.assertIn('listed but not tracked: c.md', found)
        self.assertIn('checksum failed: a.md', found)

    def test_untracked_shipped_file_is_reported(self):
        tracked = self.make('a.md')
        entries = [(sha(self.root / 'a.md'), 'a.md')]
        found = verify_manifest.problems(self.root, tracked, ['new.md'], entries, required=())
        self.assertEqual(len(found), 1)
        self.assertIn('git add', found[0])
        self.assertIn('new.md', found[0])

    def test_problems_names_a_tracked_file_the_package_does_not_ship(self):
        tracked = self.make('a.md', 'Launch-Strident.cmd.cpgz')
        entries = [(sha(self.root / 'a.md'), 'a.md')]
        found = verify_manifest.problems(self.root, tracked, [], entries, required=())
        self.assertEqual(found, ['tracked but not listed: Launch-Strident.cmd.cpgz '
                                 '(the package does not ship this path; remove it from git)'])

    def test_repository_only_paths_do_not_need_a_manifest_entry(self):
        tracked = self.make('a.md', '.gitignore', '.gitattributes',
                            '.github/workflows/verify.yml', '.devcontainer/devcontainer.json',
                            'SHA256SUMS.sig')
        entries = self.write_manifest(self.make('a.md', '.gitignore'))
        self.assertEqual(verify_manifest.manifest_names(tracked), ['.gitignore', 'a.md'])
        self.assertEqual(verify_manifest.problems(self.root, tracked, [], entries, required=()), [])

    def test_write_leaves_a_tracked_path_the_package_cannot_ship_out(self):
        entries = self.installed_folder()
        committed = [name for _, name in entries]
        tracked = committed + ['notes.cpgz']
        self.use_root()
        with mock.patch.object(verify_manifest, 'is_checkout', return_value=True), \
                mock.patch.object(verify_manifest, 'tracked_files', return_value=tracked), \
                mock.patch.object(verify_manifest, 'untracked_files', return_value=[]), \
                mock.patch.object(verify_manifest, 'committed_order', return_value=committed):
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(verify_manifest.main(['--write']), 1)
        output = stream.getvalue()
        self.assertIn('tracked but not listed: notes.cpgz', output)
        self.assertIn('remove it from git', output)
        self.assertNotIn('notes.cpgz', (self.root / 'SHA256SUMS.txt').read_text(encoding='utf-8'))

    def test_regenerated_manifest_verifies(self):
        tracked = self.make('a.md', 'z.md')
        lines, _, _ = verify_manifest.regenerate(self.root, tracked, [])
        (self.root / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        entries = verify_manifest.read_manifest(self.root)
        self.assertEqual(verify_manifest.problems(self.root, tracked, [], entries, required=()), [])

    def write_manifest(self, names):
        lines = [sha(self.root / name) + '  ' + name for name in names]
        (self.root / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return verify_manifest.read_manifest(self.root)

    def installed_folder(self):
        """A folder shaped like an installed copy: every required file plus a manifest."""
        return self.write_manifest(self.make(*verify_manifest.REQUIRED, 'docs/readme.md'))

    def use_root(self):
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)

    def test_installed_mode_accepts_files_that_match_the_shipped_manifest(self):
        entries = self.write_manifest(self.make('main.py', 'docs/readme.md', '.gitignore'))
        self.assertEqual(verify_manifest.installed_problems(self.root, entries, required=()), [])

    def test_installed_mode_names_altered_missing_and_unlisted_files(self):
        entries = self.write_manifest(self.make('main.py', 'docs/readme.md', 'docs/old.md'))
        (self.root / 'docs' / 'readme.md').write_text('edited\n', encoding='utf-8')
        (self.root / 'docs' / 'old.md').unlink()
        self.make('docs/new.md')
        found = verify_manifest.installed_problems(self.root, entries, required=())
        self.assertIn('checksum failed: docs/readme.md', found)
        self.assertIn('listed but missing from this folder: docs/old.md', found)
        self.assertIn('present in this folder but not listed: docs/new.md', found)

    def test_installed_mode_ignores_history_caches_and_working_data(self):
        entries = self.write_manifest(self.make('main.py', 'pcs_agent/runtime.py'))
        self.make('.git/config', '.venv/pyvenv.cfg', 'pcs_agent/__pycache__/runtime.pyc',
                  'workspace/task.md', 'notes/todo.md', 'docs/.DS_Store')
        self.assertEqual(verify_manifest.installed_problems(self.root, entries, required=()), [])

    def test_main_checks_an_installed_folder_without_git(self):
        self.installed_folder()
        self.use_root()
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(verify_manifest.main([]), 0)
        output = stream.getvalue()
        self.assertIn('installed copy', output)
        self.assertIn('covers all 6 files in this folder', output)

    def test_main_fails_an_installed_folder_with_one_changed_file(self):
        self.installed_folder()
        (self.root / 'pcs_agent' / 'runtime.py').write_text('changed\n', encoding='utf-8')
        self.use_root()
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(verify_manifest.main([]), 1)
        self.assertIn('checksum failed: pcs_agent/runtime.py', stream.getvalue())

    def test_write_is_refused_where_no_checkout_owns_the_folder(self):
        self.installed_folder()
        self.use_root()
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(verify_manifest.main(['--write']), 1)
        self.assertIn('--write', stream.getvalue())


if __name__ == '__main__':
    unittest.main()
