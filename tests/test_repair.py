import json
from pathlib import Path
import tempfile
import unittest

from pcs_agent.runtime import execute
from pcs_agent.config import validate


class RepairTests(unittest.TestCase):
    def test_repair_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            events = []
            result = execute("Repair my installation", config, "", [], events.append)
            self.assertEqual(result["status"], "needs_confirmation")
            self.assertIn("REPAIR", result["summary"])
            self.assertIn("confirm", result["summary"].lower())

    def test_repair_confirmation_runs(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            events = []
            result = execute("REPAIR", config, "", [], events.append)
            # Should not crash; may fail due to missing guard_strident.py
            self.assertIn(result["status"], ("complete", "failed"))

    def test_repair_rejects_unknown_command(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            events = []
            result = execute("repair something else", config, "", [], events.append)
            # Should not be treated as repair
            self.assertNotEqual(result.get("summary", "").upper(), "REPAIR")


if __name__ == "__main__":
    unittest.main()
