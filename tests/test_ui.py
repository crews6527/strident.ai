import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from pcs_agent.config import validate
from pcs_agent.ui import ConsoleWindow, Settings


class UITests(unittest.TestCase):
    def test_console_window_creation(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            window = ConsoleWindow(config)
            try:
                self.assertIsNotNone(window)
            finally:
                window.close()
                app.processEvents()

    def test_settings_dialog(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            window = ConsoleWindow(config)
            try:
                dialog = Settings(config, window)
                self.assertIsNotNone(dialog)
                dialog.close()
            finally:
                window.close()
                app.processEvents()

    def test_console_window_with_preview(self):
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder, "preview_key": "k" * 43})
            window = ConsoleWindow(config, preview=True)
            try:
                self.assertIsNotNone(window)
            finally:
                window.close()
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
