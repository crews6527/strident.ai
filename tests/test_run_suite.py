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
        # Three seconds against a one-second limit: the watchdog has to report while the
        # test is stuck, and the run has to finish normally once the test lets go.
        self.write_test('test_hang.py', '''
            import time
            import unittest

            class HangTests(unittest.TestCase):
                def test_waits_for_a_while(self):
                    time.sleep(3)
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

    def test_a_hanging_class_fixture_is_dumped_too(self):
        # No test is running inside setUpClass, so a timer cancelled between tests would
        # leave this stall silent until the job cap.
        self.write_test('test_hang_fixture.py', '''
            import time
            import unittest

            class FixtureTests(unittest.TestCase):
                @classmethod
                def setUpClass(cls):
                    time.sleep(3)

                def test_runs_once_the_fixture_finishes(self):
                    pass
            ''')
        completed = run_child([sys.executable, str(RUNNER), '-s', str(self.folder),
                               '--hang-seconds', '1'], timeout=60)
        reported = completed.stderr.replace('\r\n', '\n')
        self.assertIn('Timeout (0:00:01)!', reported)
        self.assertIn('in setUpClass', reported)
        self.assertEqual(completed.returncode, 0, reported)
        self.assertIn('\nOK', reported)

    def test_a_pattern_that_matches_nothing_fails_instead_of_reporting_ok(self):
        # Discovery finding nothing is a green run with no coverage, which is how a
        # renamed folder or a mistyped pattern would pass CI.
        self.write_test('test_ok.py', '''
            import unittest

            class OkTests(unittest.TestCase):
                def test_passes(self):
                    pass
            ''')
        completed = run_child([sys.executable, str(RUNNER), '-s', str(self.folder),
                               '-p', 'test_missing.py'], timeout=60)
        reported = completed.stderr.replace('\r\n', '\n')
        self.assertEqual(completed.returncode, 1, reported)
        self.assertIn('No tests were found', reported)
        self.assertIn("'test_missing.py'", reported)

    def test_the_expected_skip_set_is_enforced(self):
        self.write_test('test_skip.py', '''
            import unittest

            class SkipTests(unittest.TestCase):
                @unittest.skip('no display on this runner')
                def test_needs_a_display(self):
                    pass
            ''')
        skipped_id = 'test_skip.SkipTests.test_needs_a_display'
        plain = run_child([sys.executable, str(RUNNER), '-s', str(self.folder)], timeout=60)
        reported = plain.stderr.replace('\r\n', '\n')
        self.assertEqual(plain.returncode, 0, reported)
        # The runner's own per-test line names the skip and its reason; it is not listed
        # a second time.
        self.assertIn('no display on this runner', reported)
        self.assertNotIn('Skipped 1 test(s)', reported)

        expected = run_child([sys.executable, str(RUNNER), '-s', str(self.folder),
                              '--expect-skips', skipped_id], timeout=60)
        self.assertEqual(expected.returncode, 0, expected.stderr)

        drift = run_child([sys.executable, str(RUNNER), '-s', str(self.folder),
                           '--expect-skips', 'test_other.Missing.test_nothing'], timeout=60)
        reported = drift.stderr.replace('\r\n', '\n')
        self.assertEqual(drift.returncode, 1, reported)
        self.assertIn('skipped but not expected: ' + skipped_id, reported)
        self.assertIn('expected to skip but it ran: test_other.Missing.test_nothing', reported)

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
