"""Environment and invocation for the git, PowerShell and Python children tests start.

A child that inherits the developer's terminal can block while the test holds its
stdout pipe open: a git credential helper, a gpg passphrase or a host-key question
waits for a human that is not there, and the whole discover run hangs instead of
failing. A child that inherits the developer's repository pointers is worse, because
GIT_DIR and its relatives make ``git -C <temporary folder>`` operate on the checkout
the suite was started from, so a test can stage or commit into a real repository.

Both are removed here, along with the user's and the machine's git configuration, so
a fixture behaves the same on every computer and in CI.
"""

import os
import signal
import subprocess

# Set whenever git itself starts a process (a hook, `git bisect run`, some worktree
# tooling). Inherited by a test child, they redirect its repository.
REPO_POINTERS = (
    'GIT_DIR',
    'GIT_WORK_TREE',
    'GIT_INDEX_FILE',
    'GIT_OBJECT_DIRECTORY',
    'GIT_ALTERNATE_OBJECT_DIRECTORIES',
    'GIT_COMMON_DIR',
    'GIT_NAMESPACE',
    'GIT_PREFIX',
)

# Programs git or ssh would launch to ask a person for input. Removed rather than
# overridden, so the child falls back to its own defaults instead of ours.
ANSWER_HOOKS = ('GIT_ASKPASS', 'SSH_ASKPASS', 'GIT_SSH_COMMAND')


def child_environment(overrides=None):
    """The current environment without repository pointers or interactive git surfaces.

    Copying is required because ``env=`` replaces the child's environment wholesale;
    what matters is what is removed. ``overrides`` is applied last, so a test can
    still add PYTHONPATH, LOCALAPPDATA or QT_QPA_PLATFORM for its own child.
    """
    env = {name: value for name, value in os.environ.items()
           if name not in REPO_POINTERS and name not in ANSWER_HOOKS}
    env.update(
        GIT_TERMINAL_PROMPT='0',
        GIT_CONFIG_NOSYSTEM='1',
        GIT_CONFIG_GLOBAL=os.devnull,
        SSH_ASKPASS_REQUIRE='never',
    )
    if overrides:
        env.update(overrides)
    return env


def run_child(command, cwd=None, timeout=60, env=None, check=False, **options):
    """Run a test child with stdin closed, an isolated environment and a real deadline.

    ``subprocess.run`` only kills the process it started. When that process is
    PowerShell, the git it launched survives, keeps the captured stdout pipe open,
    and the re-read that ``run`` does after the kill waits on it forever, so the
    timeout never ends the hang. Here the whole tree is killed and the pipes are
    released before TimeoutExpired is raised.
    """
    capture = options.pop('capture_output', True)
    options.setdefault('text', True)
    if capture:
        options.setdefault('stdout', subprocess.PIPE)
        options.setdefault('stderr', subprocess.PIPE)
    if os.name == 'nt':
        child = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                 env=child_environment(env), **options)
    else:
        # Its own session, so a signal reaches the grandchildren it started.
        child = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                 env=child_environment(env), start_new_session=True, **options)
    try:
        stdout, stderr = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(child)
        raise subprocess.TimeoutExpired(command, timeout) from None
    result = subprocess.CompletedProcess(command, child.returncode, stdout, stderr)
    if check:
        result.check_returncode()
    return result


def kill_tree(child):
    """Kill a child process and everything it started, then release its pipes."""
    if os.name == 'nt':
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(child.pid)],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    else:
        try:
            os.killpg(os.getpgid(child.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            child.kill()
    try:
        # Reaping reads whatever is left in the pipes, which is why it needs its own
        # deadline: a grandchild that escaped the kill would otherwise block here.
        child.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
