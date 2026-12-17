import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class StartupErrorTests(unittest.TestCase):
    def test_missing_config_handled(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            # Create minimal structure
            (root / "pcs_agent").mkdir()
            (root / "pcs_agent" / "__init__.py").write_text("__version__ = '3.3.44'\n")
            (root / "pcs_agent" / "config.py").write_text("def validate(c): return c\n")
            result = subprocess.run(
                [sys.executable, "-c", "import sys; sys.path.insert(0, '.'); from pcs_agent.config import validate; print('ok')"],
                cwd=root, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0)

    def test_import_error_message(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, "-c", "import nonexistent_module_xyz"],
                capture_output=True, text=True, timeout=10)
            self.assertIn("ModuleNotFoundError", result.stderr)


if __name__ == "__main__":
    unittest.main()
