"""Update a chosen local installation with backups and failure rollback."""
from __future__ import annotations
import argparse
import base64
from datetime import datetime
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from pcs_agent import __version__

SOURCE = Path(__file__).resolve().parent
MANIFEST = 'SHA256SUMS.txt'
SIGNATURE = 'SHA256SUMS.sig'
RELEASE_KEY = 'release_key.json'
RELEASE_KEYS = 'release_keys.json'
# The signature covers the manifest and the manifest cannot cover its own signature.
UNHASHED = {MANIFEST, SIGNATURE}
MIN_MODULUS_BITS = 2048
_DIGEST_INFO_SHA256 = bytes.fromhex('3031300d060960864801650304020105000420')
SHIPPED_TOP_LEVEL_DIRS = {'pcs_agent', 'assets', 'diagnostics', 'docs', 'licenses', 'tests', 'web'}
SHIPPED_TOP_LEVEL_SUFFIXES = {'.py', '.cmd', '.ps1', '.command', '.md', '.txt'}
# Named exceptions: a root .json or .sig in general could carry private state.
SHIPPED_TOP_LEVEL_NAMES = {RELEASE_KEY, RELEASE_KEYS, SIGNATURE}
PREVIEW_ASSETS = {'web/index.html', 'web/app.js', 'web/style.css'}


def source_path_allowed(relative):
    """Whether a repository path is part of the shipped, hashed source package."""
    path = Path(relative)
    if not relative or path.is_absolute() or '..' in path.parts or '\\' in relative or ':' in relative:
        return False
    if relative == '.gitignore' or relative in SHIPPED_TOP_LEVEL_NAMES:
        return True
    if len(path.parts) > 1:
        if path.parts[0] not in SHIPPED_TOP_LEVEL_DIRS:
            return False
        return path.parts[0] != 'web' or relative in PREVIEW_ASSETS
    return path.suffix in SHIPPED_TOP_LEVEL_SUFFIXES and not path.name.startswith('.')


def shipped_file(relative):
    """Tracked repository path that belongs in SHA256SUMS.txt."""
    return relative not in UNHASHED and source_path_allowed(relative)


def _validated_key(document, name):
    """One usable rsa-sha256 public key built from its JSON document."""
    try:
        modulus, exponent = int(str(document['n']), 16), int(str(document['e']))
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(name + ' is not a usable public key: ' + str(exc)) from None
    if document.get('algorithm') != 'rsa-sha256' or exponent < 3 or exponent % 2 == 0 or exponent >= modulus:
        raise ValueError(name + ' is not an rsa-sha256 public key.')
    if modulus.bit_length() < MIN_MODULUS_BITS:
        raise ValueError(name + ' uses a %d-bit modulus; a release key must be at least %d bits, '
                         'or a forged signature is cheap to compute.' % (modulus.bit_length(), MIN_MODULUS_BITS))
    return {'algorithm': 'rsa-sha256', 'key_id': str(document.get('key_id', '')),
            'n': modulus, 'e': exponent}


def release_key(root):
    """Public release key shipped in this folder, or None while signing is not expected yet."""
    path = Path(root) / RELEASE_KEY
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError(RELEASE_KEY + ' is not a usable public key: ' + str(exc)) from None
    return _validated_key(document, RELEASE_KEY)


def release_keys(root):
    """Public keys this folder trusts, in the order they were published.

    release_keys.json lists them so a successor key can ship before it signs anything; a
    folder that only has the single release_key.json trusts that one key, which is what
    every installation made before key rotation has.
    """
    path = Path(root) / RELEASE_KEYS
    if not path.is_file():
        key = release_key(root)
        return [] if key is None else [key]
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError(RELEASE_KEYS + ' is not a usable key set: ' + str(exc)) from None
    entries = document.get('keys') if isinstance(document, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError(RELEASE_KEYS + ' is not a usable key set: it must list at least one key '
                         'under "keys".')
    keys = [_validated_key(entry, RELEASE_KEYS) for entry in entries]
    ids = [key['key_id'] for key in keys]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError(RELEASE_KEYS + ' must give every key a different, non-empty key_id.')
    return keys


def signature_ok(manifest, signature, key):
    """Whether signature is this key's RSA PKCS#1 v1.5 SHA-256 signature over manifest."""
    if signature.get('algorithm') != key['algorithm'] or signature.get('key_id') != key['key_id']:
        return False
    try:
        raw = base64.b64decode(str(signature['signature']), validate=True)
    except (KeyError, TypeError, ValueError):
        return False
    size = (key['n'].bit_length() + 7) // 8
    if len(raw) != size:
        return False
    block = pow(int.from_bytes(raw, 'big'), key['e'], key['n']).to_bytes(size, 'big')
    padding = b'\x00\x01' + b'\xff' * (size - 3 - len(_DIGEST_INFO_SHA256) - 32) + b'\x00'
    return hmac.compare_digest(block, padding + _DIGEST_INFO_SHA256 + hashlib.sha256(manifest).digest())


def signature_key(manifest, signature, keys):
    """The trusted key that signed manifest, or None when the signature is not one of theirs."""
    if isinstance(keys, dict):
        keys = [keys]
    for key in keys or ():
        if signature_ok(manifest, signature, key):
            return key
    return None


def check_signature(source, keys=None):
    """Refuse a package that is unsigned while a release key is expected.

    The keys installed with the previous release are the anchor when there is one, so a
    replaced download cannot swap in its own key; the keys shipped in the package are used
    only before the first signed installation. A package signed by any trusted key is
    accepted, which is how a successor key takes over from the key that installed it.
    Returns the key id that signed it.
    """
    source = Path(source)
    keys = release_keys(source) if keys is None else keys
    if isinstance(keys, dict):
        keys = [keys]
    if not keys:
        return None
    path = source / SIGNATURE
    expected = RELEASE_KEYS if (source / RELEASE_KEYS).is_file() else RELEASE_KEY
    if not path.is_file():
        raise ValueError('This package is not signed: ' + SIGNATURE + ' is missing and ' + expected
                         + ' in this folder says releases are signed. Get the release again.')
    try:
        signature = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError(SIGNATURE + ' is not readable: ' + str(exc)) from None
    key = signature_key((source / MANIFEST).read_bytes(), signature, keys) \
        if isinstance(signature, dict) else None
    if key is None:
        raise ValueError('The signature does not match ' + MANIFEST + ', so this download was altered. '
                         'Do not install it; get the release again.')
    return key['key_id']


def manifest_files(source):
    manifest = source / 'SHA256SUMS.txt'
    files = {}
    for line in manifest.read_text(encoding='utf-8').splitlines():
        digest, relative = line.split('  ', 1)
        path = Path(relative)
        if path.is_absolute() or '..' in path.parts or relative in files:
            raise ValueError('Invalid package path.')
        if not source_path_allowed(relative):
            raise ValueError('Package contains a non-source or private path: ' + relative)
        if not (source / path).resolve().is_relative_to(source.resolve()):
            raise ValueError('Package path escapes the source folder.')
        if hashlib.sha256((source / path).read_bytes()).hexdigest() != digest:
            raise ValueError('Package checksum failed: ' + relative)
        files[relative] = digest
    if not {'main.py', 'pcs_agent/runtime.py', 'pcs_agent/compliance.py', 'requirements.txt', 'verify_app.py'}.issubset(files):
        raise ValueError('The package is incomplete.')
    check_signature(source)
    files[MANIFEST] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    if (source / SIGNATURE).is_file():
        files[SIGNATURE] = hashlib.sha256((source / SIGNATURE).read_bytes()).hexdigest()
    return files


def installed_files(target):
    """Files the installed package listed before this update, or none if it has no manifest."""
    try:
        text = (target / 'SHA256SUMS.txt').read_text(encoding='utf-8')
    except OSError:
        return []
    names = []
    for line in text.splitlines():
        if not line.strip():
            continue
        _, separator, relative = line.partition('  ')
        path = Path(relative)
        if not separator or not relative or path.is_absolute() or '..' in path.parts:
            raise ValueError('The installed SHA256SUMS.txt has an unusable path: ' + repr(relative))
        names.append(relative)
    return names


def requirement_pins(target):
    """Exact dependency pins the installation expects, read from its own requirements.txt."""
    try:
        text = (target / 'requirements.txt').read_text(encoding='utf-8')
    except OSError:
        return {}
    pins = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        name, separator, version = line.partition('==')
        if separator and name and version:
            pins[name] = version
    return pins


def interpreter(target):
    return target / ('.venv/Scripts/python.exe' if sys.platform == 'win32' else '.venv/bin/python')


def validate_target(target, files, source=SOURCE):
    target = Path(target).resolve()
    if target == source.resolve():
        raise ValueError('Select the existing installation, not the extracted update folder. To install a new copy, use Install-Strident.cmd.')
    for relative in ('main.py', 'Launch-Strident.cmd', 'pcs_agent/runtime.py'):
        if not (target / relative).is_file():
            raise ValueError('Select the existing Strident folder containing main.py, Launch-Strident.cmd and pcs_agent.')
    if not interpreter(target).is_file():
        raise ValueError('This installation has no virtual environment. Use Install-Strident.cmd in the new source folder instead.')
    for relative in files:
        if not (target / relative).resolve().is_relative_to(target):
            raise ValueError('An installed path resolves outside the chosen folder: ' + relative)
    return target


# The launch guard starts the window in a child process, so guard_strident.py counts as the app.
RUNNING_PROCESSES = '''import json, pathlib, psutil, sys
root = pathlib.Path(sys.argv[1]).resolve()
names = {'main.py', 'guard_strident.py', 'live_preview.py', 'enable_phone.py', 'verify_idle.py',
         'diagnose_ollama.py', 'diagnose_install.py', 'configure_fast_writing.py'}
found = []
for process in psutil.process_iter():
    try:
        args = process.cmdline()
        if not any(pathlib.Path(arg).name.lower() in names for arg in args):
            continue
        if pathlib.Path(process.cwd()).resolve() == root or any(str(root).casefold() in arg.casefold() for arg in args):
            found.append({'pid': process.pid, 'command': ' '.join(args)[:200]})
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        pass
print(json.dumps(found))
'''
CLOSE_PROCESSES = '''import json, psutil, sys
processes = []
for pid in json.loads(sys.argv[1]):
    try: processes.append(psutil.Process(pid))
    except (psutil.NoSuchProcess, psutil.AccessDenied): pass
for process in processes:
    try: process.terminate()
    except (psutil.NoSuchProcess, psutil.AccessDenied): pass
_, alive = psutil.wait_procs(processes, timeout=10)
for process in alive:
    try: process.kill()
    except (psutil.NoSuchProcess, psutil.AccessDenied): pass
_, alive = psutil.wait_procs(alive, timeout=5)
print(json.dumps([process.pid for process in alive]))
'''


def running_processes(target):
    """Strident and its diagnostics processes opened from this folder."""
    result = subprocess.run([str(interpreter(target)), '-c', RUNNING_PROCESSES, str(Path(target).resolve())],
                            capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError('Could not check whether Strident is running: '
                           + (result.stderr.strip() or result.stdout.strip()))
    try:
        found = json.loads(result.stdout.strip() or '[]')
    except ValueError as exc:
        raise RuntimeError('The running-process check returned an unusable answer: '
                           + result.stdout.strip()[:300]) from exc
    return [item for item in found if isinstance(item, dict) and item.get('pid')]


def close_processes(target, pids):
    """Terminate these processes, then kill survivors. Returns the PIDs still running."""
    result = subprocess.run([str(interpreter(target)), '-c', CLOSE_PROCESSES,
                             json.dumps([int(pid) for pid in pids])],
                            capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError('Could not close Strident: ' + (result.stderr.strip() or result.stdout.strip()))
    try:
        return [int(pid) for pid in json.loads(result.stdout.strip() or '[]')]
    except (ValueError, TypeError) as exc:
        raise RuntimeError('The close request returned an unusable answer: '
                           + result.stdout.strip()[:300]) from exc


def check_not_running(target, ask=input, interactive=None):
    """Stop if this folder's app is open, after offering to close it.

    Closing is only offered where a console can answer the prompt; a scripted update
    (--source or --target, CI, a redirected stdin) stops with the message instead.
    """
    interactive = sys.stdin.isatty() if interactive is None else interactive
    running = running_processes(target)
    if not running:
        return
    pids = [int(item['pid']) for item in running]
    if interactive:
        print('Strident is open from this folder:', flush=True)
        for item in running:
            print('  PID ' + str(item['pid']) + '  ' + str(item.get('command', ''))[:160], flush=True)
        print('Unsaved work in that window is lost if it is closed now.', flush=True)
        if str(ask('Close it and continue the update? [y/N] ')).strip().casefold() in {'y', 'yes'}:
            left = close_processes(target, pids)
            if not left and not running_processes(target):
                print('Strident closed; continuing with the backup and copy.', flush=True)
                return
            print('PID ' + ', '.join(str(pid) for pid in left or pids) + ' did not close.', flush=True)
    raise RuntimeError('Close Strident and its diagnostics in this folder first (PID '
                       + ', '.join(str(pid) for pid in pids) + '), then run this update again.')


def installed_updater(target):
    """The updater script the guard verifies in an installation, or None."""
    path = Path(target) / 'apply_update.py'
    return path if path.is_file() else None


def trusted_environment():
    """Environment for the installed updater: no Python or Qt overrides from this shell."""
    return {name: value for name, value in os.environ.items()
            if not name.upper().startswith(('PYTHON', 'QT_'))}


def delegate_update(target, source, runner=subprocess.run):
    """Apply the update with the installed copy, whose code the guard verified at launch.

    The download's own scripts cannot be the integrity decision: a replaced package can
    contain code that skips the check or trusts a key it brought along. The installed copy
    ships inside the tree the guard hashes, so it is the anchor.
    """
    target = Path(target).resolve()
    updater = installed_updater(target)
    if updater is None:
        raise ValueError('This installation has a release key but no apply_update.py, so it cannot '
                         'verify the download itself. Run Recover-Strident.cmd in that folder first.')
    if '--source' not in updater.read_text(encoding='utf-8', errors='replace'):
        raise ValueError('The updater installed here predates package signature checks and cannot '
                         'verify this download. Recover this installation with Recover-Strident.cmd first.')
    python = interpreter(target)
    if not Path(python).is_file():
        raise ValueError('This installation has no virtual environment. Run Recover-Strident.cmd in that folder first.')
    result = runner([str(python), str(updater), '--target', str(target), '--source', str(Path(source).resolve())],
                    cwd=str(target), env=trusted_environment())
    return result.returncode


def installed_versions(python, names):
    """Versions of these distributions installed for the given interpreter, None when absent."""
    code = ('import importlib.metadata as metadata, json, sys\n'
            'found = {}\n'
            'for name in json.loads(sys.argv[1]):\n'
            '    try: found[name] = metadata.version(name)\n'
            '    except metadata.PackageNotFoundError: found[name] = None\n'
            'print(json.dumps(found))\n')
    result = subprocess.run([str(python), '-c', code, json.dumps(sorted(names))],
                            capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError('Could not read the installed dependency versions: '
                           + (result.stderr.strip() or result.stdout.strip()))
    return json.loads(result.stdout)


def restore_dependencies(python, versions):
    """Reinstall the recorded versions. True when the interpreter reports them again."""
    wanted = {name: version for name, version in versions.items() if version}
    if not wanted:
        return True
    pins = [name + '==' + version for name, version in sorted(wanted.items())]
    result = subprocess.run([str(python), '-m', 'pip', 'install', '--disable-pip-version-check', *pins],
                            capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        return False
    return installed_versions(python, wanted) == wanted


# Headless post-copy checks, run by the installed interpreter. The full suite and the model
# diagnostic stay in CI and in Check-Strident.cmd; an update checks what a copy can break.
SMOKE_IMPORTS = '''import pathlib, sys
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).resolve()))
import main
import pcs_agent.coding
import pcs_agent.compliance
import pcs_agent.runtime
import pcs_agent.server
import pcs_agent.store
import pcs_agent.tools
import pcs_agent.ui
print("Imported main and the agent modules.")
'''
DIRECT_COMMAND = '''import pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).resolve()))
with tempfile.TemporaryDirectory() as data:
    from pcs_agent.config import validate
    from pcs_agent.runtime import execute
    config = validate({"data_dir": data, "workspace": data, "model": ""})
    result = execute("System health", config, "", [], lambda event: None)
    assert result["status"] == "complete", result.get("summary")
    evidence = result.get("evidence") or [{}]
    assert evidence[0].get("tool") == "system_health", "the direct command did not run its tool"
print("Direct command completed: System health")
'''


def headless_environment():
    """No display and no Python or Qt overrides from this shell."""
    return {**trusted_environment(), 'QT_QPA_PLATFORM': 'offscreen'}


def verify(target):
    """Install the new pins, then check files, imports and one direct command.

    The full test suite runs in CI and in the installer; repeating it here made an update
    slow and still could not answer the user's model, so the update checks the copy instead.
    """
    python = str(interpreter(target))
    subprocess.run([python, '-c', 'import sys; assert sys.version_info[:2] == (3,12), "Python 3.12 is required"'], cwd=target, check=True, timeout=10)
    subprocess.run([python, '-m', 'pip', 'install', '-r', 'requirements.txt'], cwd=target, check=True, timeout=300)
    subprocess.run([python, '-m', 'pip', 'check'], cwd=target, check=True, timeout=30)
    subprocess.run([python, '-I', 'guard_strident.py', '--integrity'], cwd=target, check=True, timeout=60)
    subprocess.run([python, '-I', '-c', SMOKE_IMPORTS, str(target)], cwd=target, check=True, timeout=60,
                   env=headless_environment())
    subprocess.run([python, '-I', '-c', DIRECT_COMMAND, str(target)], cwd=target, check=True, timeout=120,
                   env=headless_environment())


def install(source, target, files, verifier=verify):
    if not (target / 'backups').resolve().is_relative_to(target.resolve()):
        raise ValueError('Backup folder resolves outside the installation.')
    # The keys installed by the previous release decide, so a replaced download is refused
    # even when it brings a key and a signature of its own.
    check_signature(source, release_keys(target))
    backup = target / 'backups' / ('strident-' + __version__ + '-' + datetime.now().strftime('%Y%m%d_%H%M%S') + '-' + uuid.uuid4().hex[:6])
    backup.mkdir(parents=True)
    if not backup.resolve().is_relative_to(target.resolve()):
        raise ValueError('Backup folder resolves outside the installation.')
    pins = requirement_pins(target)
    before = None
    if pins:
        try:
            before = installed_versions(interpreter(target), pins)
        except Exception as exc:
            print('Could not record the installed dependency versions: ' + str(exc), flush=True)
    original, removed = [], []
    for relative in files:
        path = target / relative
        if path.exists():
            if not path.is_file(): raise ValueError('Installed source path is not a file: ' + relative)
            saved = backup / relative
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, saved)
            original.append(relative)
    # Files the previous package listed but this one does not: archived reports, renamed docs.
    for relative in installed_files(target):
        path = target / relative
        if relative in files or not path.is_file():
            continue
        if not path.resolve().is_relative_to(target.resolve()):
            raise ValueError('An installed path resolves outside the chosen folder: ' + relative)
        saved = backup / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, saved)
        removed.append(relative)
    (backup / 'restore-index.json').write_text(json.dumps({'original_files': original, 'new_files': [p for p in files if p not in original], 'removed_files': removed, 'dependencies_before': before}, indent=2), encoding='utf-8')
    changed = []
    try:
        for relative in files:
            path = target / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + '.update-' + uuid.uuid4().hex[:8])
            try:
                shutil.copy2(source / relative, temp)
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
            changed.append(relative)
        for relative in removed:
            (target / relative).unlink(missing_ok=True)
        verifier(target)
    except Exception:
        for relative in reversed(changed):
            if relative in original: shutil.copy2(backup / relative, target / relative)
            else: (target / relative).unlink(missing_ok=True)
        for relative in removed:
            path = target / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup / relative, path)
        print('Source changes rolled back. Backup: ' + str(backup), flush=True)
        if before:
            try:
                restored = restore_dependencies(interpreter(target), before)
            except Exception:
                restored = False
            if restored:
                print('Dependencies restored to the versions this installation had before the update.', flush=True)
            else:
                print('The previous dependency versions could not be reinstalled. Personal settings/database were not part of this update; run Recover-Strident.cmd in this folder before launching.', flush=True)
        else:
            print('Personal settings/database were not part of this update.', flush=True)
        raise
    return backup


# The signed-in user's desktop may be redirected (OneDrive), so ask Windows for it instead of
# assuming %USERPROFILE%\Desktop. ConvertTo-Json keeps paths with spaces and backslashes intact.
SHORTCUT_READ_SCRIPT = '''$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$desktop = [Environment]::GetFolderPath("DesktopDirectory")
$path = Join-Path $desktop "Strident.AI.lnk"
if (-not (Test-Path -LiteralPath $path)) {
    [pscustomobject]@{ exists = $false; path = $path } | ConvertTo-Json -Compress
    exit 0
}
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
[pscustomobject]@{ exists = $true; path = $path; arguments = $shortcut.Arguments; working_directory = $shortcut.WorkingDirectory } | ConvertTo-Json -Compress
'''


def read_desktop_shortcut(runner=subprocess.run):
    """Details of the signed-in user's Strident.AI desktop shortcut, {} when there is none."""
    if sys.platform != 'win32':
        return {}
    encoded = base64.b64encode(SHORTCUT_READ_SCRIPT.encode('utf-16-le')).decode('ascii')
    result = runner(['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:300]
                           or 'PowerShell could not read the desktop shortcut.')
    try:
        details = json.loads(result.stdout.strip() or '{}')
    except ValueError as exc:
        raise RuntimeError('The shortcut check returned an unusable answer: '
                           + result.stdout.strip()[:300]) from exc
    return details if isinstance(details, dict) else {}


def shortcut_folder(arguments, working_directory=''):
    """Installation folder a Strident.AI shortcut starts, or None when it cannot be read."""
    match = re.search(r'([^"]*?Launch-Strident\.cmd)', str(arguments or ''), re.IGNORECASE)
    if match:
        return Path(match.group(1)).parent
    folder = str(working_directory or '').strip()
    return Path(folder) if folder else None


def same_folder(left, right):
    """Whether two installation folders resolve to the same location."""
    try:
        return os.path.normcase(str(Path(left).resolve())) == os.path.normcase(str(Path(right).resolve()))
    except OSError:
        return False


def retarget_desktop_shortcut(target, runner=subprocess.run):
    """Write the desktop shortcut for this installation, using the copy just updated."""
    script = Path(target) / 'Create-Desktop-Shortcut.ps1'
    if not script.is_file():
        raise RuntimeError('Create-Desktop-Shortcut.ps1 is missing from ' + str(target) + '.')
    result = runner(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script),
                     '-StridentFolder', str(target)], timeout=60)
    if result.returncode != 0:
        raise RuntimeError('Create-Desktop-Shortcut.ps1 exited with code ' + str(result.returncode) + '.')


def ensure_desktop_shortcut(target, ask=input, interactive=None, reader=None, retarget=None, windows=None):
    """Check the desktop shortcut starts the updated folder and offer to retarget it.

    Runs after a successful update. A scripted update (redirected stdin, CI) never prompts:
    it prints the command that fixes the shortcut and leaves the completed update alone.
    """
    windows = (sys.platform == 'win32') if windows is None else windows
    if not windows:
        return None
    interactive = sys.stdin.isatty() if interactive is None else interactive
    reader = read_desktop_shortcut if reader is None else reader
    retarget = retarget_desktop_shortcut if retarget is None else retarget
    target = Path(target).resolve()
    command = 'Create-Desktop-Shortcut.cmd'
    try:
        details = reader()
    except Exception as exc:
        print('Could not check the desktop shortcut: ' + str(exc), flush=True)
        print('After the update, run ' + command + ' in ' + str(target) + ' to point the shortcut at it.', flush=True)
        return None
    if not details.get('exists'):
        print('No Strident.AI desktop shortcut was found.', flush=True)
        if not interactive:
            print('To create one for this folder, run ' + command + ' in ' + str(target) + '.', flush=True)
            return None
        if str(ask('Create a desktop shortcut for ' + str(target) + '? [Y/n] ')).strip().casefold() in {'', 'y', 'yes'}:
            try:
                retarget(target)
                print('Desktop shortcut now starts this folder: ' + str(target), flush=True)
            except Exception as exc:
                print('The shortcut could not be created: ' + str(exc), flush=True)
                print('Run ' + command + ' in ' + str(target) + ' to retry.', flush=True)
        else:
            print('The shortcut was not created. Run ' + command + ' in ' + str(target) + ' when you want one.', flush=True)
        return None
    folder = shortcut_folder(details.get('arguments'), details.get('working_directory'))
    if folder is not None and same_folder(folder, target):
        print('Desktop shortcut already starts this folder.', flush=True)
        return None
    shown = str(folder) if folder is not None else 'an unreadable folder'
    print('The desktop shortcut starts ' + shown + ', not the folder just updated (' + str(target) + ').', flush=True)
    if not interactive:
        print('To point it at this update, run ' + command + ' in ' + str(target) + '.', flush=True)
        return None
    if str(ask('Point the desktop shortcut at the updated folder? [Y/n] ')).strip().casefold() in {'', 'y', 'yes'}:
        try:
            retarget(target)
            print('Desktop shortcut now starts this folder: ' + str(target), flush=True)
        except Exception as exc:
            print('The shortcut could not be retargeted: ' + str(exc), flush=True)
            print('Run ' + command + ' in ' + str(target) + ' to retry.', flush=True)
    else:
        print('The shortcut was not changed. Run ' + command + ' in ' + str(target) + ' to point it at this update.', flush=True)
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', type=Path)
    parser.add_argument('--source', type=Path)
    args = parser.parse_args()
    source = (args.source or SOURCE).resolve()
    try:
        files = manifest_files(source)
        target = validate_target(args.target or Path(input('Paste the EXISTING Strident folder containing main.py and .venv: ').strip().strip('"')), files, source)
        print('Updating this installation: ' + str(target), flush=True)
        if release_keys(target):
            updater = installed_updater(target)
            if updater is None or Path(__file__).resolve() != updater.resolve():
                print('This installation has a release key, so its own updater verifies the download and applies it.', flush=True)
                code = delegate_update(target, source)
                if code == 0:
                    ensure_desktop_shortcut(target)
                return code
        check_not_running(target)
        backup = install(source, target, files)
        print('Source copied; file integrity, imports and one direct command passed. Backup: ' + str(backup), flush=True)
        ensure_desktop_shortcut(target)
        print('Launch this folder: ' + str(target / 'Launch-Strident.cmd'), flush=True)
        print('Confirm Strident.AI ' + __version__ + ' in the title. Enter Check compliance. The logs must say Route: compliance checks.', flush=True)
        print('For the separate model problem, run Check-Strident.cmd in this installed folder and retain Strident_Diagnostics.json.', flush=True)
        return 0
    except Exception as exc:
        print('STOPPED: ' + str(exc), flush=True)
        return 1


if __name__ == '__main__': raise SystemExit(main())
