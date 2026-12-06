"""The suite runner dumps every thread when a test hangs, and stays quiet for a quick run."""
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from child_env import run_child

RUNNER = Path(__file__).resolve().parent.parent / 'run_suite.py'


class RunSuiteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='strident-run-suite-')
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write_test(self, name, source):
        (self.folder / name).write_text(textwrap.dedent(source).lstrip(), encoding='utf-8')

    def test_a_hanging_test_dumps_every_thread_and_the_run_still_passes(self):
        # Four seconds against a one-second limit: the watchdog has to report while the
        # test is stuck, and the run has to finish normally once the test lets go.
        self.write_test('test_hang.py', '''
            import time
            import unittest

            class HangTests(unittest.TestCase):
                def test_waits_for_a_while(self):
                    time.sleep(4)
            ''')
        completed = run_child([sys.executable, str(RUNNER), '-s', str(self.folder),
                               '--hang-seconds', '1'], timeout=60)
        reported = completed.stderr.replace('\r\n', '\n')
        self.assertIn('Timeout (0:00:01)!', reported)
        self.assertIn('most recent call first', reported)
        self.assertIn('in test_waits_for_a_while', reported)
        self.assertIn('Thread 0x', reported)
        self.assertEqual(completed.returncode, 0, reported)
        self.assertIn('\nOK', reported)

    def test_a_quick_test_reports_nothing_and_passes_like_discover(self):
        self.write_test('test_ok.py', '''
            import unittest

            class OkTests(unittest.TestCase):
                def test_passes(self):
                    self.assertTrue(True)
            ''')
        completed = run_child([sys.executable, str(RUNNER), '-s', str(self.folder)],
                              timeout=60)
        reported = completed.stderr.replace('\r\n', '\n')
        self.assertEqual(completed.returncode, 0, reported)
        self.assertIn('Ran 1 test', reported)
        self.assertIn('\nOK', reported)
        self.assertNotIn('Timeout (', reported)
