import hashlib
import tempfile
import unittest
from pathlib import Path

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

    def test_untracked_shipped_file_blocks_a_write(self):
        tracked = self.make('a.md')
        entries = [(sha(self.root / 'a.md'), 'a.md')]
        found = verify_manifest.problems(self.root, tracked, ['new.md'], entries, required=())
        self.assertEqual(len(found), 1)
        self.assertIn('git add', found[0])
        self.assertIn('new.md', found[0])

    def test_regenerated_manifest_verifies(self):
        tracked = self.make('a.md', 'z.md')
        lines, _, _ = verify_manifest.regenerate(self.root, tracked, [])
        (self.root / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        entries = verify_manifest.read_manifest(self.root)
        self.assertEqual(verify_manifest.problems(self.root, tracked, [], entries, required=()), [])

    def test_untracked_files_are_filtered_to_shipped_paths(self):
        self.assertEqual(verify_manifest.shipped(['notes.tmp', 'a.md', '', 'SHA256SUMS.txt']), ['a.md'])


if __name__ == '__main__':
    unittest.main()
