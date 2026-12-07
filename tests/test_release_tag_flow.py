"""The release step must publish the archive it hashes, not only describe it.

The GitHub side is exercised with a stub `gh` on PATH: it records every call, answers the
release lookup from a JSON file and hashes the file it is given, so the test can check the
asset GitHub would report without uploading anything or needing a token.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

POWERSHELL = shutil.which('powershell.exe') or shutil.which('powershell') or shutil.which('pwsh')
ROOT = Path(__file__).resolve().parent.parent
SLUG = 'example/strident-ai'
TAG = 'v3.3.31'
PACKAGE = 'strident-ai-3.3.31.zip'
URL = 'https://github.com/' + SLUG + '/releases/download/' + TAG + '/' + PACKAGE

STUB = '''import hashlib, json, os, sys
from pathlib import Path

args = sys.argv[1:]
with open(os.environ['GH_STUB_LOG'], 'a', encoding='utf-8') as handle:
    handle.write(json.dumps(args) + '\\n')

state = Path(os.environ['GH_STUB_STATE']) / 'release.json'


def fail(message):
    print('gh: ' + message, file=sys.stderr)
    raise SystemExit(1)


def asset(path, tag):
    data = Path(path).read_bytes()
    name = Path(path).name
    return {
        'name': name,
        'size': len(data),
        'digest': 'sha256:' + hashlib.sha256(data).hexdigest(),
        'browser_download_url': ('https://github.com/' + os.environ['GH_STUB_SLUG']
                                 + '/releases/download/' + tag + '/' + name),
    }


if args[:1] == ['api']:
    parts = (args[1] if len(args) > 1 else '').split('/')
    if len(parts) != 6 or parts[:1] != ['repos'] or parts[3:5] != ['releases', 'tags']:
        fail('unexpected api path ' + ' '.join(args[1:]))
    if not state.is_file():
        fail('Not Found (HTTP 404)')
    data = json.loads(state.read_text(encoding='utf-8'))
    if data['tag_name'] != parts[5]:
        fail('Not Found (HTTP 404)')
    print(json.dumps(data))
    raise SystemExit(0)

if args[:2] in (['release', 'create'], ['release', 'upload']):
    tag, path = args[2], args[3]
    if args[1] == 'create':
        notes = args[args.index('--notes-file') + 1]
        data = {'tag_name': tag, 'name': 'Strident.AI ' + tag.lstrip('v'),
                'body': Path(notes).read_text(encoding='utf-8'), 'assets': []}
    else:
        if not state.is_file():
            fail('Not Found (HTTP 404)')
        data = json.loads(state.read_text(encoding='utf-8'))
    data['assets'].append(asset(path, tag))
    state.write_text(json.dumps(data), encoding='utf-8')
    if args[1] == 'create':
        # Real gh prints the release page URL here, not the asset URL.
        print('https://github.com/' + os.environ['GH_STUB_SLUG'] + '/releases/tag/' + tag)
    raise SystemExit(0)

fail('unsupported gh arguments: ' + ' '.join(args))
'''


def git(cwd, *args):
    result = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise AssertionError('git ' + ' '.join(args) + ' failed: ' + (result.stderr or result.stdout))
    return result.stdout.strip()


def seed_repository(root):
    """A bare remote, a seed, and an installed copy whose release commit is only on origin."""
    remote = root / 'remote.git'
    seed = root / 'seed'
    installed = root / 'installed'
    git(root, 'init', '--bare', str(remote))
    git(root, '--git-dir', str(remote), 'symbolic-ref', 'HEAD', 'refs/heads/strident.ai')
    git(root, 'init', str(seed))
    git(seed, 'config', 'user.name', 'Release Test')
    git(seed, 'config', 'user.email', 'release@example.invalid')
    git(seed, 'checkout', '-b', 'strident.ai')
    version_file = seed / 'pcs_agent' / '__init__.py'
    version_file.parent.mkdir(parents=True)
    version_file.write_text('__version__ = "3.3.30"\n', encoding='utf-8')
    (seed / 'SHA256SUMS.txt').write_text('0' * 64 + '  pcs_agent/__init__.py\n', encoding='utf-8')
    git(seed, 'add', '.')
    git(seed, 'commit', '-m', '3.3.30')
    first = git(seed, 'rev-parse', 'HEAD')
    git(seed, 'remote', 'add', 'origin', str(remote))
    git(seed, 'push', 'origin', 'strident.ai')
    version_file.write_text('__version__ = "3.3.31"\n', encoding='utf-8')
    git(seed, 'add', 'pcs_agent/__init__.py')
    git(seed, 'commit', '-m', '3.3.31')
    release = git(seed, 'rev-parse', 'HEAD')
    git(seed, 'push', 'origin', 'strident.ai')
    # The installed copy's shape: the working files report the new version, HEAD and the
    # remote-tracking ref still point at the old commit, and the release commit exists
    # only on origin. Only the script's own fetch can make it visible.
    git(seed, 'reset', '--mixed', first)
    shutil.copytree(seed, installed)
    git(installed, 'update-ref', 'refs/remotes/origin/strident.ai', first)
    return installed, release


def install_stub(root):
    """A `gh` on PATH that records calls, hashes what it is given, and answers the lookup."""
    stub = root / 'stub'
    stub.mkdir()
    script = stub / 'gh_stub.py'
    script.write_text(STUB, encoding='utf-8')
    (stub / 'gh.cmd').write_text(
        '@echo off\r\n"%s" "%s" %%*\r\nexit /b %%ERRORLEVEL%%\r\n' % (sys.executable, script),
        encoding='ascii')
    state = root / 'gh-state'
    state.mkdir()
    log = root / 'gh.log'
    log.write_text('', encoding='utf-8')
    environment = {
        'PATH': str(stub) + os.pathsep + os.environ.get('PATH', ''),
        'GH_STUB_STATE': str(state),
        'GH_STUB_LOG': str(log),
        'GH_STUB_SLUG': SLUG,
    }
    return environment, state, log


def run_script(installed, environment, extra=()):
    embedded = installed / 'Tag-Strident-Release.ps1'
    shutil.copy2(ROOT / 'Tag-Strident-Release.ps1', embedded)
    command = [POWERSHELL, '-NoProfile']
    if sys.platform == 'win32':
        command += ['-ExecutionPolicy', 'Bypass']
    command += ['-File', str(embedded), *extra]
    full_environment = dict(os.environ)
    full_environment.update(environment)
    return subprocess.run(command, cwd=installed, capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=180, env=full_environment)


def recorded(log):
    return [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]


@unittest.skipUnless(sys.platform == 'win32' and POWERSHELL,
                     'Windows PowerShell is required to run the release-tag script')
class FetchedReleaseCommitTests(unittest.TestCase):
    def test_fetch_retry_in_an_installed_copy_finds_the_new_release_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            installed, release = seed_repository(root)
            environment, state, log = install_stub(root)
            result = run_script(installed, environment, ['-RepoSlug', SLUG])
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.assertIn('fetching origin', output)
            self.assertIn('Pushed v3.3.31', output)
            self.assertIn(release, output)
            self.assertEqual(
                git(root, '--git-dir', str(root / 'remote.git'), 'rev-parse', 'v3.3.31^{commit}'),
                release)

            # The archive is the download, so the tag has to name its bytes, not just the
            # source tree the manifest covers.
            archive = installed / 'dist' / PACKAGE
            self.assertTrue(archive.is_file(), output)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertIn('SHA256: ' + digest, output)
            self.assertFalse(archive.with_name(archive.name + '.sha256').exists(),
                             'the hash belongs in the tag and the release notes, not in a '
                             'file that travels with the archive')
            tag_message = git(root, '--git-dir', str(root / 'remote.git'), 'cat-file', 'tag', TAG)
            self.assertIn('Package: ' + PACKAGE, tag_message)
            self.assertIn('SHA256: ' + digest, tag_message)
            with zipfile.ZipFile(archive) as package:
                self.assertIn('strident-ai-3.3.31/pcs_agent/__init__.py', package.namelist())

            # And the download a customer is sent to is that same file, published as the
            # release asset with its hash in the notes.
            self.assertEqual([line for line in output.splitlines()
                              if line.startswith('Download: ')],
                             ['Download: ' + URL], output)
            calls = recorded(log)
            self.assertEqual(calls[0][:2], ['api', 'repos/' + SLUG + '/releases/tags/' + TAG])
            created = [call for call in calls if call[:2] == ['release', 'create']]
            self.assertEqual(len(created), 1, calls)
            self.assertEqual(created[0][2], TAG)
            self.assertEqual(created[0][3], str(archive))
            self.assertIn(SLUG, created[0])
            published = json.loads((state / 'release.json').read_text(encoding='utf-8'))
            self.assertEqual(published['tag_name'], TAG)
            self.assertEqual(published['assets'][0]['name'], PACKAGE)
            self.assertEqual(published['assets'][0]['digest'], 'sha256:' + digest)
            self.assertIn('SHA-256: ' + digest, published['body'])
            self.assertIn('Source code', published['body'])
            self.assertIn('Get-FileHash', published['body'])
            self.assertEqual([call for call in calls if call[1:2] == ['upload']], [])

    def test_a_published_zip_with_different_bytes_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            installed, release = seed_repository(root)
            environment, state, log = install_stub(root)
            archive = installed / 'dist' / PACKAGE
            archive.parent.mkdir()
            git(installed, 'archive', '--format=zip', '--prefix=strident-ai-3.3.31/',
                '-o', str(archive), release)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            (state / 'release.json').write_text(json.dumps({
                'tag_name': TAG, 'name': 'Strident.AI 3.3.31', 'body': '',
                'assets': [{'name': PACKAGE, 'size': archive.stat().st_size,
                            'digest': 'sha256:' + '0' * 64,
                            'browser_download_url': URL}],
            }), encoding='utf-8')

            result = run_script(installed, environment, ['-RepoSlug', SLUG])
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn('hashes to sha256:' + digest, output)
            self.assertIn('Nothing was uploaded', output)
            calls = recorded(log)
            self.assertEqual([call for call in calls if call[1:2] in (['create'], ['upload'])], [])


if __name__ == '__main__':
    unittest.main()
