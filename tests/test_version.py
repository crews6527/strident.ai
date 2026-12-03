import re
import unittest
from pathlib import Path

from pcs_agent import __version__, changelog_entry


class VersionTests(unittest.TestCase):
    def first_line(self, name):
        text = (Path(__file__).resolve().parent.parent / name).read_text(encoding='utf-8')
        return next(line.strip() for line in text.splitlines() if line.strip())

    def readme(self):
        return (Path(__file__).resolve().parent.parent / 'README.md').read_text(encoding='utf-8')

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

    def test_readme_names_the_tag_the_current_release_carries(self):
        found = re.search(r'current release is tagged `v(\d+\.\d+\.\d+)`', self.readme())
        self.assertIsNotNone(found, 'README.md must name the tag the current release carries')
        self.assertEqual(found.group(1), __version__,
                         'README.md names v' + str(found and found.group(1))
                         + ' as the current release tag')

    def test_readme_release_text_names_only_the_current_version(self):
        """The tag claim, the resolution examples and the verification pointer track __version__.

        README.md named `v3.3.32` as the tag of the current release while the build reported
        3.3.37, and its `Tag-Strident-Release.ps1` description resolved `v3.3.30` and quoted
        `__version__ = "3.3.27"`, so the page described a release two builds behind the code.
        The tag section is generic (`v<version>`), and every version the page pins must be the
        current one, so the documented tag cannot drift again without failing this check.
        """
        text = self.readme()
        start = text.index('## Tag a release')
        section = text[start:text.index('\n## ', start)]
        pinned = sorted({f for f in re.findall(r'v(\d+\.\d+\.\d+)', section) if f != __version__})
        self.assertEqual(pinned, [], 'README.md "Tag a release" pins ' + ', '.join(pinned)
                         + '; use `v<version>` or the current v' + __version__)
        quoted = sorted({f for f in re.findall(r'__version__ = "(\d+\.\d+\.\d+)"', section)
                         if f != __version__})
        self.assertEqual(quoted, [], 'README.md "Tag a release" quotes __version__ = "'
                         + '", "'.join(quoted) + '" instead of the current one')
        record = re.search(r'records the checks run for (\d+\.\d+\.\d+)', text)
        self.assertIsNotNone(record, 'README.md must point at the verification record for this release')
        self.assertEqual(record.group(1), __version__, 'README.md points at the '
                         + (record.group(1) if record else '') + ' verification record')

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
