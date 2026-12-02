"""A copy started from another folder names its build and the shortcut's."""
import os
from pathlib import Path
import tempfile
import unittest

import guard_strident as guard


def make_install(folder, version):
    module = Path(folder) / 'pcs_agent'
    module.mkdir(parents=True, exist_ok=True)
    (module / '__init__.py').write_text(f'"""fixture"""\n__version__ = "{version}"\n', encoding='utf-8')
    return Path(folder)


def make_shortcut(folder, target, launcher='Launch-Strident.cmd'):
    # A .lnk keeps its string data as UTF-16LE; the launcher path is in the arguments.
    payload = ' /d /s /c ""' + str(Path(target) / launcher) + '""'
    (Path(folder) / 'Strident.AI.lnk').write_bytes(b'\x4c\x00\x00\x00' + payload.encode('utf-16-le'))
    return Path(folder) / 'Strident.AI.lnk'


class BuildNoticeTests(unittest.TestCase):
    def test_running_copy_reads_its_own_build(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(guard.launch_build(make_install(folder, '3.2.9')), '3.2.9')

    def test_missing_folder_reports_no_build(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(guard.launch_build(Path(folder) / 'absent'))

    def test_shortcut_folder_comes_from_the_launcher_arguments(self):
        with tempfile.TemporaryDirectory() as folder:
            shortcut = make_shortcut(folder, Path(folder) / 'installed app')
            self.assertTrue(guard.same_folder(guard.shortcut_folder(shortcut),
                                             Path(folder) / 'installed app'))

    def test_shortcut_without_the_launcher_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            shortcut = make_shortcut(folder, Path(folder) / 'installed app', launcher='other.cmd')
            self.assertIsNone(guard.shortcut_folder(shortcut))

    def test_older_copy_names_both_builds_and_folders(self):
        with tempfile.TemporaryDirectory() as folder:
            running = make_install(Path(folder) / 'old copy', '3.2.9')
            installed = make_install(Path(folder) / 'installed app', '3.3.33')
            shortcut = make_shortcut(folder, installed)
            notice = guard.running_copy_notice(running, shortcut)
            self.assertIn('Running build 3.2.9 in ' + str(running.resolve()), notice)
            self.assertIn('Installed build 3.3.33 in ' + str(installed), notice)
            self.assertIn(str(shortcut), notice)
            self.assertIn('This copy is older.', notice)

    def test_newer_copy_asks_to_repoint_the_shortcut(self):
        with tempfile.TemporaryDirectory() as folder:
            running = make_install(Path(folder) / 'new copy', '3.3.34')
            installed = make_install(Path(folder) / 'installed app', '3.3.33')
            notice = guard.running_copy_notice(running, make_shortcut(folder, installed))
            self.assertIn('Running build 3.3.34 in ' + str(running.resolve()), notice)
            self.assertIn('This copy is newer than the installed one.', notice)
            self.assertIn('Create-Desktop-Shortcut.cmd', notice)

    def test_same_build_in_another_folder_is_still_named(self):
        with tempfile.TemporaryDirectory() as folder:
            running = make_install(Path(folder) / 'copy', '3.3.33')
            installed = make_install(Path(folder) / 'installed app', '3.3.33')
            notice = guard.running_copy_notice(running, make_shortcut(folder, installed))
            self.assertIn('Both copies report the same build.', notice)

    def test_launch_from_the_shortcut_folder_is_silent(self):
        with tempfile.TemporaryDirectory() as folder:
            installed = make_install(Path(folder) / 'installed app', '3.3.33')
            self.assertIsNone(guard.running_copy_notice(installed, make_shortcut(folder, installed)))

    @unittest.skipIf(os.name == 'nt', 'symlink creation needs developer mode on Windows')
    def test_same_folder_through_a_symlinked_alias_is_silent(self):
        # CI found the same shortcut folder reported as different through RUNNER~1 and
        # /private/var; resolving both sides keeps that alias silent.
        with tempfile.TemporaryDirectory() as folder:
            installed = make_install(Path(folder) / 'installed app', '3.3.34')
            alias = Path(folder) / 'alias'
            alias.symlink_to(installed, target_is_directory=True)
            self.assertIsNone(guard.running_copy_notice(alias, make_shortcut(folder, alias)))

    def test_no_shortcut_is_silent(self):
        with tempfile.TemporaryDirectory() as folder:
            running = make_install(folder, '3.3.33')
            self.assertIsNone(guard.running_copy_notice(running, Path(folder) / 'missing.lnk'))


if __name__ == '__main__':
    unittest.main()
