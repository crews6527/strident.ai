"""The suite runner dumps every thread when a test hangs, and otherwise passes through."""
import subprocess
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

    def test_a_hanging_test_is_named_and_every_thread_is_dumped(self):
        self.write_test('test_hang.py', '''
            import time
            import unittest

            class HangTests(unittest.TestCase):
                def test_waits_on_a_child_that_never_answers(self):
                    time.sleep(120)
            ''')
        # The test never returns, so the run is still going when the deadline here passes;
        # what matters is what the watchdog had already written to stderr by then.
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            run_child([sys.executable, str(RUNNER), '-s', str(self.folder),
                       '--hang-seconds', '2'], timeout=12)
        reported = caught.exception.stderr or ''
        self.assertIn('Suite watchdog: test_hang.HangTests.'
                      'test_waits_on_a_child_that_never_answers has run for', reported)
        self.assertIn('most recent call first', reported)
        self.assertIn('in test_waits_on_a_child_that_never_answers', reported)
        self.assertIn('Thread 0x', reported)

    def test_a_passing_module_reports_like_discover(self):
        self.write_test('test_ok.py', '''
            import unittest

            class OkTests(unittest.TestCase):
                def test_passes(self):
                    self.assertTrue(True)
            ''')
        completed = run_child([sys.executable, str(RUNNER), '-s', str(self.folder)],
                              timeout=60)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn('Ran 1 test', completed.stderr)
        self.assertIn('\nOK', completed.stderr.replace('\r\n', '\n'))
