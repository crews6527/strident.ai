import hashlib
import tempfile
import unittest
from pathlib import Path

from guard_strident import check_integrity, check_dependencies


class VerifyManifestTests(unittest.TestCase):
    def test_integrity_check(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            files = ["main.py", "guard_strident.py"]
            for name in files:
                (root / name).write_text("# verified\n")
            (root / "SHA256SUMS.txt").write_text("".join(
                hashlib.sha256((root / p).read_bytes()).hexdigest() + "  " + p + "\n" for p in files))
            self.assertEqual(check_integrity(root), len(files))

    def test_missing_file_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "main.py").write_text("# verified\n")
            (root / "SHA256SUMS.txt").write_text(hashlib.sha256(b"# verified\n").hexdigest() + "  main.py\n")
            with self.assertRaises(Exception):
                check_integrity(root)


if __name__ == "__main__":
    unittest.main()
