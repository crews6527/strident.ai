import unittest
from pathlib import Path


class VersionTests(unittest.TestCase):
    def test_version_is_3_3_44(self):
        from pcs_agent import __version__
        self.assertEqual(__version__, "3.3.44")

    def test_changelog_mentions_version(self):
        root = Path(__file__).resolve().parents[1]
        changelog = (root / "CHANGELOG.md").read_text()
        self.assertIn("3.3.44", changelog)

    def test_readme_mentions_version(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root / "README.md").read_text()
        self.assertIn("3.3.44", readme)

    def test_start_here_mentions_version(self):
        root = Path(__file__).resolve().parents[1]
        start = (root / "START-HERE.txt").read_text()
        self.assertIn("3.3.44", start)

    def test_verification_doc_mentions_version(self):
        root = Path(__file__).resolve().parents[1]
        doc = (root / "docs/verification.md").read_text()
        self.assertIn("3.3.44", doc)


if __name__ == "__main__":
    unittest.main()
