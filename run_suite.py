"""Run the test suite under a hang watchdog.

    python run_suite.py                       # the full suite, like discover -s tests -v
    python run_suite.py -s tests -p test_child_env.py
    python run_suite.py --hang-seconds 60 -q

The full suite takes about eight minutes, and a test that blocks - on a child process
that never closes a pipe, on a window that never appears, on a model request - leaves a
discover run printing nothing until CI's own job timeout ends it, with no record of
which test was running or where it stopped. This runs the same discovery as
`python -m unittest discover -s tests -v` and watches it: when no test has finished for
HANG_SECONDS (300 by default) it prints the name of the test that was running and the
stack of every thread through faulthandler, then repeats every HANG_SECONDS until the
run ends. Discovery is watched too, so a module that hangs while it is being imported
is named as well. A run that only finishes slowly reports once and keeps going, so the
watchdog never turns a slow machine into a failure.
"""
from __future__ import annotations

import argparse
import faulthandler
import sys
import threading
import time
import unittest
from functools import partial

HANG_SECONDS = 300


class HangWatchdog:
    """Dump every thread when one test sits for longer than the limit."""

    def __init__(self, limit, stream=None):
        self.limit = limit
        self.stream = stream if stream is not None else sys.stderr
        self.current = 'importing the tests'
        self._since = time.monotonic()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def started(self, test):
        self.current = test.id()
        self._since = time.monotonic()

    def finished(self, test):
        self.current = 'between tests'
        self._since = time.monotonic()

    def _watch(self):
        while not self._stop.wait(1):
            waited = time.monotonic() - self._since
            if waited < self.limit:
                continue
            print('\nSuite watchdog: ' + self.current + ' has run for '
                  + f'{waited:.0f}s without finishing; every thread is dumped below.\n',
                  file=self.stream, flush=True)
            faulthandler.dump_traceback(file=self.stream, all_threads=True)
            self._since = time.monotonic()

    def __enter__(self):
        self._thread = threading.Thread(target=self._watch, name='suite-watchdog',
                                        daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exception):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(5)
        return False


class WatchedResult(unittest.TextTestResult):
    """A text result that tells the watchdog when a test starts and finishes."""

    def __init__(self, *arguments, watchdog, **options):
        super().__init__(*arguments, **options)
        self.watchdog = watchdog

    def startTest(self, test):
        super().startTest(test)
        self.watchdog.started(test)

    def stopTest(self, test):
        try:
            super().stopTest(test)
        finally:
            self.watchdog.finished(test)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Run the test suite, dumping every stack when a test hangs.')
    parser.add_argument('-s', '--start-directory', default='tests',
                        help='folder discovery starts in (default: tests)')
    parser.add_argument('-p', '--pattern', default='test*.py',
                        help='file pattern discovery matches (default: test*.py)')
    parser.add_argument('-q', '--quiet', action='store_true',
                        help='one character per test instead of one line')
    parser.add_argument('--hang-seconds', type=int, default=HANG_SECONDS,
                        help='seconds a test may run before its stack is dumped '
                             f'(default: {HANG_SECONDS})')
    options = parser.parse_args(argv)
    if options.hang_seconds < 1:
        parser.error('--hang-seconds must be at least 1')

    # A crash anywhere in the suite dumps too, not just a hang.
    faulthandler.enable()
    watchdog = HangWatchdog(options.hang_seconds)
    with watchdog:
        print('Suite watchdog: any test still running after '
              + f'{options.hang_seconds}s dumps every thread stack.', file=sys.stderr,
              flush=True)
        suite = unittest.TestLoader().discover(options.start_directory,
                                               pattern=options.pattern)
        result = unittest.TextTestRunner(
            verbosity=1 if options.quiet else 2,
            resultclass=partial(WatchedResult, watchdog=watchdog)).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
