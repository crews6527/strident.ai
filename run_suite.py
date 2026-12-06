"""Run the test suite under a hang watchdog.

    python run_suite.py                       # the full suite, like discover -s tests -v
    python run_suite.py -s tests -p test_child_env.py
    python run_suite.py --hang-seconds 60

The full suite takes about nine minutes, and a test that blocks - on a child process that
never closes a pipe, on a window that never appears, on a model request - leaves a
discover run printing nothing until CI's own job timeout ends it, with no record of what
was running or where it stopped. This runs the same discovery as
`python -m unittest discover -s tests -v` and re-arms faulthandler's timer as each test
finishes: something still running HANG_SECONDS (300 by default) later prints "Timeout"
and the stack of every thread, right after the progress line that named it, and again
every HANG_SECONDS while it stays stuck. Resetting per test rather than timing the whole
run is what keeps a suite that is merely slow from reporting a false hang, and it also
times the gaps between tests, so a class or module fixture (setUpClass, setUpModule) that
blocks is dumped too. Discovery is armed the same way, so a module that hangs while it is
being imported is shown as well, and a discovery that finds nothing exits non-zero instead
of reporting an empty run as a pass. The run ends by naming every skip and its reason, and
--expect-skips takes the ids this platform should skip, so a platform path that quietly
loses its coverage fails the run instead of showing up as one more 'skipped' in an OK line.
"""
from __future__ import annotations

import argparse
import faulthandler
import sys
import unittest
from functools import partial

HANG_SECONDS = 300


class WatchedResult(unittest.TextTestResult):
    """Restart the watchdog as each test ends, so it also covers the fixtures between them."""

    def __init__(self, *arguments, hang_seconds, **options):
        super().__init__(*arguments, **options)
        self.hang_seconds = hang_seconds

    def reset_timer(self):
        faulthandler.dump_traceback_later(self.hang_seconds, repeat=True)

    def startTest(self, test):
        super().startTest(test)
        self.reset_timer()

    def stopTest(self, test):
        super().stopTest(test)
        # What runs next may be setUpClass, tearDownClass, setUpModule or tearDownModule,
        # where no test is running to be named; give each its own full window instead of
        # cancelling the timer and leaving the stall unseen.
        self.reset_timer()


def skip_summary(result):
    """The skips this run reported, as (test id, reason) pairs in test-id order."""
    return sorted((str(test.id()), str(reason)) for test, reason in result.skipped)


def skip_drift(skips, expected):
    """Skips that should not have happened, and expected skips that ran instead."""
    found = {test_id for test_id, _ in skips}
    wanted = {name.strip() for name in (expected or '').split(',') if name.strip()}
    return sorted(found - wanted), sorted(wanted - found)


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
    parser.add_argument('--expect-skips', metavar='IDS',
                        help='comma-separated test ids this platform should skip; any '
                             'other skip, or an expected one that runs, fails the run')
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
    skips = skip_summary(result)
    if skips:
        print('Skipped %d test(s):' % len(skips), file=sys.stderr)
        for test_id, reason in skips:
            print('  %s: %s' % (test_id, reason), file=sys.stderr)
    if result.testsRun == 0:
        # An empty suite is vacuously successful, so a renamed folder or a mistyped
        # pattern would otherwise print OK and turn CI green with nothing run at all.
        print('No tests were found under %r matching %r.' % (options.start_directory,
                                                             options.pattern),
              file=sys.stderr, flush=True)
        return 1
    if options.expect_skips is not None:
        unexpected, restored = skip_drift(skips, options.expect_skips)
        if unexpected or restored:
            print('The skips do not match --expect-skips:', file=sys.stderr, flush=True)
            for test_id in unexpected:
                print('  skipped but not expected: %s' % test_id, file=sys.stderr)
            for test_id in restored:
                print('  expected to skip but it ran: %s (update --expect-skips if that '
                      'coverage is real)' % test_id, file=sys.stderr)
            return 1
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
