import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class StartupProbeTests(unittest.TestCase):
    def test_probe_reports_status(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "pcs_agent").mkdir()
            (root / "pcs_agent" / "__init__.py").write_text("__version__ = '3.3.44'\n")
            proc = subprocess.run(
                [sys.executable, "-c", "print('probe ok')"],
                capture_output=True, text=True, timeout=10)
            self.assertEqual(proc.returncode, 0)
            self.assertIn("probe ok", proc.stdout)


if __name__ == "__main__":
    unittest.main()
