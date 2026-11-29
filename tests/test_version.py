import re
import unittest
from pathlib import Path

from pcs_agent import __version__, changelog_entry


class VersionTests(unittest.TestCase):
    def first_line(self, name):
        text = (Path(__file__).resolve().parent.parent / name).read_text(encoding='utf-8')
        return next(line.strip() for line in text.splitlines() if line.strip())

    def test_version_is_a_three_part_number(self):
        self.assertRegex(__version__, r'^\d+\.\d+\.\d+$')

    def test_newest_changelog_entry_matches_the_installed_version(self):
        version, date = changelog_entry()
        self.assertEqual(version, __version__,
                         'CHANGELOG.md newest entry does not match pcs_agent.__version__')
        self.assertRegex(date, r'^\d{4}-\d{2}-\d{2}$')

    def test_changelog_entries_are_unique_and_newest_first(self):
        text = (Path(__file__).resolve().parent.parent / 'CHANGELOG.md').read_text(encoding='utf-8')
        entries = re.findall(r'^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$', text, re.MULTILINE)
        versions = [version for version, _ in entries]
        self.assertEqual(len(versions), len(set(versions)), 'CHANGELOG.md repeats a version')
        self.assertEqual(versions, sorted(versions, key=lambda v: tuple(int(p) for p in v.split('.')), reverse=True),
                         'CHANGELOG.md entries are not newest first')
        self.assertIn(__version__, versions)

    def test_readme_heading_matches_the_installed_version(self):
        heading = self.first_line('README.md')
        self.assertTrue(heading.startswith('# '), 'README.md must open with a heading: ' + heading)
        found = re.search(r'\((\d+\.\d+\.\d+)\)', heading)
        self.assertIsNotNone(found, 'README.md heading must name the version: ' + heading)
        self.assertEqual(found.group(1), __version__,
                         'README.md heading does not match pcs_agent.__version__: ' + heading)

    def test_start_here_banner_matches_the_installed_version(self):
        banner = self.first_line('START-HERE.txt')
        self.assertIn('STRIDENT.AI', banner,
                      'START-HERE.txt must open with the version banner: ' + banner)
        found = re.search(r'\b(\d+\.\d+\.\d+)\b', banner)
        self.assertIsNotNone(found, 'START-HERE.txt banner must name the version: ' + banner)
        self.assertEqual(found.group(1), __version__,
                         'START-HERE.txt banner does not match pcs_agent.__version__: ' + banner)


if __name__ == '__main__':
    unittest.main()
