import tempfile
import unittest
from unittest.mock import patch
from pcs_agent.runtime import execute
from pcs_agent.config import validate


class SearchResultsTests(unittest.TestCase):
    def test_search_results_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            events = []
            # Mock the search to return results
            with patch("pcs_agent.tools.ToolRunner.search_web", return_value={"ok": True, "results": [{"title": "Test", "url": "http://test.com", "snippet": "snippet"}]}):
                result = execute("search for test", config, "", [], events.append)
            self.assertEqual(result["status"], "complete")
            self.assertTrue(result["evidence"])

    def test_search_no_results(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            events = []
            with patch("pcs_agent.tools.ToolRunner.search_web", return_value={"ok": True, "results": []}):
                result = execute("search for nonexistent", config, "", [], events.append)
            self.assertEqual(result["status"], "complete")


if __name__ == "__main__":
    unittest.main()
