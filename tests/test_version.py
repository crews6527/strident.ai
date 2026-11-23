import unittest

from pcs_agent import __version__, changelog_entry


class VersionTests(unittest.TestCase):
    def test_version_is_a_three_part_number(self):
        self.assertRegex(__version__, r'^\d+\.\d+\.\d+$')

    def test_newest_changelog_entry_matches_the_installed_version(self):
        version, date = changelog_entry()
        self.assertEqual(version, __version__,
                         'CHANGELOG.md newest entry does not match pcs_agent.__version__')
        self.assertRegex(date, r'^\d{4}-\d{2}-\d{2}$')

    def test_changelog_entries_are_unique_and_newest_first(self):
        from pathlib import Path
        import re
        text = (Path(__file__).resolve().parent.parent / 'CHANGELOG.md').read_text(encoding='utf-8')
        entries = re.findall(r'^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$', text, re.MULTILINE)
        versions = [version for version, _ in entries]
        self.assertEqual(len(versions), len(set(versions)), 'CHANGELOG.md repeats a version')
        self.assertEqual(versions, sorted(versions, key=lambda v: tuple(int(p) for p in v.split('.')), reverse=True),
                         'CHANGELOG.md entries are not newest first')
        self.assertIn(__version__, versions)


if __name__ == '__main__':
    unittest.main()
