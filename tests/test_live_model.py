"""Opt-in smoke check against a real local Ollama model.

The rest of the suite replaces Ollama with fakes, so it cannot see a cold model
load, a real prompt budget or a real stream. Run this one explicitly:

    STRIDENT_LIVE_OLLAMA=1 STRIDENT_LIVE_MODEL=qwen3.5:2b \
        python -m unittest tests.test_live_model -v
"""
import os
import tempfile
import unittest

from pcs_agent.config import validate
from pcs_agent.runtime import execute

MODEL = os.environ.get("STRIDENT_LIVE_MODEL", "qwen3.5:2b")


@unittest.skipUnless(os.environ.get("STRIDENT_LIVE_OLLAMA") == "1",
                     "Set STRIDENT_LIVE_OLLAMA=1 with Ollama running and the model installed.")
class LiveModelTests(unittest.TestCase):
    def test_text_answer_and_direct_action(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"model": MODEL, "data_dir": folder})
            text = execute("Write two short sentences about a lighthouse.", config, "", [], lambda event: None)
            self.assertEqual(text["status"], "complete", text.get("summary"))
            self.assertTrue(text["reply"].strip())
            action = execute("Help", config, "", [], lambda event: None)
            self.assertEqual(action["status"], "complete", action.get("summary"))
            self.assertTrue(action["evidence"])


if __name__ == "__main__":
    unittest.main()
