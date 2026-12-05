import os
import subprocess
import sys
import time
import unittest
from unittest import mock

import psutil

from child_env import child_environment, popen_child, run_child

# A child that starts a grandchild inheriting the captured pipes, reports both pids and
# then waits. The grandchild keeps the pipe open after the child itself is killed, which
# is the shape that used to make the read after a timeout wait for the whole sleep.
HOLDER = """
import os, subprocess, sys, time
grandchild = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
print('child %d grandchild %d' % (os.getpid(), grandchild.pid), flush=True)
time.sleep(120)
"""

# Prints every inherited GIT_* variable, one per line, so an injected setting shows up.
REPORTER = """
import os
for name, value in sorted(os.environ.items()):
    if name.startswith('GIT_'):
        print(name + '=' + value)
"""

INJECTED = {
    'GIT_CONFIG_COUNT': '1',
    'GIT_CONFIG_KEY_0': 'credential.helper',
    'GIT_CONFIG_VALUE_0': 'manager',
    'GIT_CONFIG_PARAMETERS': "'credential.helper=manager'",
    'GIT_SSH_VARIANT': 'plink',
    'GIT_SSH': '/nonexistent/plink',
    'GIT_DIR': '/nonexistent/repository',
}


def reported_pids(text):
    """The two pids the holder prints, or [] if its output was not kept."""
    return [int(part) for part in (text or '').replace('grandchild', ' ').split()
            if part.isdigit()]


def alive(pid):
    try:
        return psutil.Process(pid).is_running()
    except psutil.NoSuchProcess:
        return False


def wait_until_gone(pids, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not any(alive(pid) for pid in pids):
            return True
        time.sleep(0.05)
    return not any(alive(pid) for pid in pids)


def kill_quietly(pids):
    for pid in pids:
        try:
            psutil.Process(pid).kill()
        except psutil.Error:
            pass


class TimeoutTests(unittest.TestCase):
    def test_a_grandchild_holding_the_pipes_does_not_extend_the_deadline(self):
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            run_child([sys.executable, '-c', HOLDER], timeout=2)
        elapsed = time.monotonic() - started
        error = caught.exception
        pids = reported_pids(error.output)
        self.addCleanup(kill_quietly, pids)
        self.assertEqual(error.timeout, 2)
        self.assertEqual(len(pids), 2,
                         'the timeout kept no output from the child: %r' % (error.output,))
        # The grandchild holds the pipe for 120 s, so a deadline that waited on it would
        # take the whole sleep; the tree kill's own drain deadline is ten seconds.
        self.assertLess(elapsed, 30, 'the deadline waited for the grandchild holding the pipes')
        self.assertTrue(wait_until_gone(pids), 'a process outlived the timeout: %r' % (pids,))

    def test_the_timeout_carries_what_the_child_printed_before_it_stopped(self):
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            run_child([sys.executable, '-c',
                       "import time; print('waiting on something', flush=True); time.sleep(60)"],
                      timeout=2)
        self.assertIn('waiting on something', caught.exception.output or '')

    def test_a_child_that_finishes_returns_its_text_output(self):
        result = run_child([sys.executable, '-c',
                            "import sys; sys.stdout.write('hi\\n'); sys.stderr.write('there\\n')"],
                           timeout=30)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, 'hi\n', 'there\n'))

    def test_popen_child_starts_with_no_input_and_captured_output(self):
        child = popen_child([sys.executable, '-c',
                             'import sys; print(sys.stdin.read() == "", flush=True)'])
        stdout, stderr = child.communicate(timeout=30)
        self.assertEqual(child.returncode, 0)
        self.assertEqual((stdout, stderr), ('True\n', ''))


class EnvironmentTests(unittest.TestCase):
    def test_injected_git_configuration_is_removed_from_the_child_environment(self):
        with mock.patch.dict(os.environ, INJECTED):
            env = child_environment()
        for name in INJECTED:
            self.assertNotIn(name, env)
        self.assertEqual(env['GIT_CONFIG_GLOBAL'], os.devnull)
        self.assertEqual(env['GIT_CONFIG_NOSYSTEM'], '1')
        self.assertEqual(env['GIT_TERMINAL_PROMPT'], '0')
        self.assertEqual(env['SSH_ASKPASS_REQUIRE'], 'never')

    def test_injected_git_configuration_never_reaches_a_real_child(self):
        with mock.patch.dict(os.environ, INJECTED):
            result = run_child([sys.executable, '-c', REPORTER], timeout=30)
        reported = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        for name in INJECTED:
            self.assertNotIn(name, reported)
        self.assertEqual(reported['GIT_CONFIG_GLOBAL'], os.devnull)
        self.assertEqual(reported['GIT_CONFIG_NOSYSTEM'], '1')

    def test_overrides_still_reach_the_child(self):
        env = child_environment({'PYTHONPATH': '/tmp/example', 'LOCALAPPDATA': '/tmp/local'})
        self.assertEqual(env['PYTHONPATH'], '/tmp/example')
        self.assertEqual(env['LOCALAPPDATA'], '/tmp/local')


if __name__ == '__main__':
    unittest.main()
