"""How tests start child processes: an isolated environment and a deadline that ends.

Two things go wrong when a test lets a child inherit this process as-is. A child that
inherits the terminal can block while the test holds its stdout pipe open — a git
credential helper, a gpg passphrase or a host-key question waits for a human that is
not there — and a timeout does not help, because ``subprocess.run`` kills only the
process it started: the git PowerShell launched keeps the captured pipe open and the
re-read after the kill waits on it forever. A child that inherits the repository
pointers in GIT_DIR and its relatives is worse: ``git -C <temporary folder>`` then
operates on the checkout the suite was started from, so a test can stage or commit
into a real repository. Children are therefore always built here, with the environment
cleaned below, and a deadline that kills the whole tree and releases the pipes. Closing
stdin and keeping the output text is part of that, not incidental: the tests assert on
strings, and a child that could read the terminal would wait for an answer no test can
give.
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
ANSWER_HOOKS = ('GIT_ASKPASS', 'SSH_ASKPASS')

# Removed by prefix, because names cannot cover them all. GIT_CONFIG_COUNT with
# GIT_CONFIG_KEY_n/GIT_CONFIG_VALUE_n, GIT_CONFIG_PARAMETERS and a bare GIT_CONFIG
# inject settings that outlive GIT_CONFIG_GLOBAL (a credential helper among them), and
# GIT_SSH can point at a GUI helper just like GIT_SSH_COMMAND.
INHERITED_PREFIXES = ('GIT_CONFIG', 'GIT_SSH')


def child_environment(overrides=None):
    """The current environment without repository pointers or interactive git surfaces.

    Copying is required because ``env=`` replaces the child's environment wholesale;
    what matters is what is removed. ``overrides`` is applied last, so a test can
    still add PYTHONPATH, LOCALAPPDATA or QT_QPA_PLATFORM for its own child.
    """
    env = {name: value for name, value in os.environ.items()
           if name not in REPO_POINTERS and name not in ANSWER_HOOKS
           and not name.startswith(INHERITED_PREFIXES)}
    env.update(
        GIT_TERMINAL_PROMPT='0',
        GIT_CONFIG_NOSYSTEM='1',
        GIT_CONFIG_GLOBAL=os.devnull,
        SSH_ASKPASS_REQUIRE='never',
    )
    if overrides:
        env.update(overrides)
    return env


def popen_child(command, cwd=None, overrides=None, **options):
    """Start a test child: stdin closed, output captured as text, isolated environment.

    ``overrides`` are added to that environment, not substituted for it. ``options`` are
    Popen settings beyond the fixed ones, in practice the encoding for a child whose
    output is not UTF-8.
    """
    fixed = dict(stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                 text=True, env=child_environment(overrides))
    if os.name != 'nt':
        # Its own session, so a signal reaches the grandchildren it started.
        fixed['start_new_session'] = True
    return subprocess.Popen(command, cwd=cwd, **{**fixed, **options})


def run_child(command, cwd=None, timeout=60, overrides=None, check=False, **options):
    """Run a test child to completion, killing its whole tree if the deadline passes."""
    child = popen_child(command, cwd=cwd, overrides=overrides, **options)
    try:
        stdout, stderr = child.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        output, errors = kill_tree(child)
        # On Windows the first communicate() raises without the output it had already
        # collected, so the pipes drained by the kill are attached: a timeout has to
        # show what the child was printing when it stopped answering.
        if error.output is None:
            error.output = output
        if error.stderr is None:
            error.stderr = errors
        raise error from None
    result = subprocess.CompletedProcess(command, child.returncode, stdout, stderr)
    if check:
        result.check_returncode()
    return result


def kill_tree(child):
    """Kill a child and everything it started, returning what was left in its pipes."""
    if os.name == 'nt':
        # This runs inside the handler that is holding the child's output, so it must not
        # be able to raise and replace that exception with its own failure.
        try:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(child.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(os.getpgid(child.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            child.kill()
    try:
        # Reaping reads whatever is left in the pipes, which is why it needs its own
        # deadline: a grandchild that escaped the kill would otherwise block here.
        return child.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        return None, None
