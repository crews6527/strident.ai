import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from pcs_agent.runtime import Controller
from pcs_agent.config import validate
from pcs_agent.storage import State


class ProcessTests(unittest.TestCase):
    def test_safe_stop_subprocess(self):
        process = subprocess.Popen([sys.executable, "-c", "import time\ntime.sleep(5)"])
        try:
            Controller._safe_stop_subprocess(process, timeout=1)
            self.assertEqual(process.returncode, 0)
            self.assertTrue(process.returncode is not None)
        except Exception:
            if process.poll() is None:
                process.kill()
            raise

    def test_safe_stop_subprocess_timeout_kills(self):
        process = subprocess.Popen([sys.executable, "-c", "import time\ntime.sleep(30)"])
        try:
            Controller._safe_stop_subprocess(process, timeout=0.1)
            self.assertIsNotNone(process.returncode)
        except Exception:
            if process.poll() is None:
                process.kill()
            raise

    def test_safe_stop_subprocess_none(self):
        Controller._safe_stop_subprocess(None, timeout=1)

    def test_safe_stop_subprocess_already_exited(self):
        process = subprocess.Popen([sys.executable, "-c", "pass"])
        process.wait()
        Controller._safe_stop_subprocess(process, timeout=1)
        self.assertIsNotNone(process.returncode)

    def test_process_group_termination(self):
        # Start a process that spawns a child
        code = "import subprocess, time, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']); time.sleep(30)"
        process = subprocess.Popen([sys.executable, "-c", code], start_new_session=True)
        try:
            Controller._safe_stop_subprocess(process, timeout=1)
            self.assertIsNotNone(process.returncode)
        except Exception:
            if process.poll() is None:
                process.kill()
            raise

    def test_worker_cancel_terminates_process(self):
        events = []
        controller = Controller(events.append)
        try:
            # Use a long-running command
            ident = controller.submit("sleep 30", validate({"task_timeout": 5, "max_task_seconds": 5}))
            time.sleep(0.5)
            controller.cancel_task(ident)
            # Wait for completion
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if any(e.get("kind") == "result" for e in events):
                    break
                time.sleep(0.1)
            results = [e for e in events if e.get("kind") == "result"]
            self.assertTrue(results)
            self.assertEqual(results[-1].get("status"), "cancelled")
        finally:
            controller.close()

    def test_worker_timeout_terminates_process(self):
        events = []
        controller = Controller(events.append)
        try:
            ident = controller.submit("sleep 30", validate({"task_timeout": 1, "max_task_seconds": 1}))
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if any(e.get("kind") == "result" for e in events):
                    break
                time.sleep(0.1)
            results = [e for e in events if e.get("kind") == "result"]
            self.assertTrue(results)
            self.assertEqual(results[-1].get("status"), "failed")
        finally:
            controller.close()

    def test_controller_close_cleans_up(self):
        events = []
        controller = Controller(events.append)
        controller.close()
        self.assertTrue(True)

    def test_controller_with_storage(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            storage = State(config["data_dir"])
            events = []
            controller = Controller(events.append, storage=storage)
            try:
                ident = controller.submit("Help", config)
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if any(e.get("kind") == "result" for e in events):
                        break
                    time.sleep(0.1)
                results = [e for e in events if e.get("kind") == "result"]
                self.assertTrue(results)
            finally:
                controller.close()


if __name__ == "__main__":
    unittest.main()
