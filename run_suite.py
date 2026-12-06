"""Run the test suite under a hang watchdog.

    python run_suite.py                       # the full suite, like discover -s tests -v
    python run_suite.py -s tests -p test_child_env.py
    python run_suite.py --hang-seconds 60

The full suite takes about nine minutes, and a test that blocks - on a child process that
never closes a pipe, on a window that never appears, on a model request - leaves a
discover run printing nothing until CI's own job timeout ends it, with no record of what
was running or where it stopped. This runs the same discovery as
`python -m unittest discover -s tests -v` and arms faulthandler's timer once per test: a
test still running HANG_SECONDS (300 by default) later prints "Timeout" and the stack of
every thread, right after the progress line that named it, and again every HANG_SECONDS
while it stays stuck. Timing each test rather than the whole run is what keeps a suite
that is merely slow from reporting a false hang. Discovery is armed too, so a module that
hangs while it is being imported is shown as well.
"""
from __future__ import annotations

import argparse
import faulthandler
import sys
import unittest
from functools import partial

HANG_SECONDS = 300


class WatchedResult(unittest.TextTestResult):
    """Arm the watchdog for one test at a time, so only a test that stalls reports."""

    def __init__(self, *arguments, hang_seconds, **options):
        super().__init__(*arguments, **options)
        self.hang_seconds = hang_seconds

    def startTest(self, test):
        super().startTest(test)
        faulthandler.dump_traceback_later(self.hang_seconds, repeat=True)

    def stopTest(self, test):
        faulthandler.cancel_dump_traceback_later()
        super().stopTest(test)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Run the test suite, dumping every stack when a test hangs.')
    parser.add_argument('-s', '--start-directory', default='tests',
                        help='folder discovery starts in (default: tests)')
    parser.add_argument('-p', '--pattern', default='test*.py',
                        help='file pattern discovery matches (default: test*.py)')
    parser.add_argument('--hang-seconds', type=int, default=HANG_SECONDS,
                        help='seconds a test may run before its stack is dumped '
                             f'(default: {HANG_SECONDS})')
    options = parser.parse_args(argv)
    if options.hang_seconds < 1:
        parser.error('--hang-seconds must be at least 1')

    faulthandler.enable()  # a crash dumps too, not only a hang
    print('Suite watchdog: a test still running after '
          f'{options.hang_seconds}s prints every thread stack.', file=sys.stderr, flush=True)
    faulthandler.dump_traceback_later(options.hang_seconds, repeat=True)
    suite = unittest.TestLoader().discover(options.start_directory, pattern=options.pattern)
    result = unittest.TextTestRunner(
        verbosity=2, resultclass=partial(WatchedResult,
                                         hang_seconds=options.hang_seconds)).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
