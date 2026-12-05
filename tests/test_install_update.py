from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

from apply_update import (check_not_running, ensure_desktop_shortcut, install, installed_versions,
                          manifest_files, restore_dependencies, running_processes, shortcut_folder,
                          source_path_allowed, validate_target, verify)
from child_env import kill_tree, popen_child, run_child
from diagnose_install import installation_report, collect_model_evidence
from pcs_agent.config import validate


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / 'source'
        self.target = self.root / 'target'
        self.source.mkdir(); self.target.mkdir()
        self.files = {'main.py': 'new main', 'Launch-Strident.cmd': 'launcher', 'pcs_agent/runtime.py': 'new runtime', 'pcs_agent/compliance.py': 'new checker', 'requirements.txt': 'pins', 'verify_app.py': 'checks'}
        for name, content in self.files.items():
            file = self.source / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        for name in ('main.py', 'Launch-Strident.cmd', 'pcs_agent/runtime.py'):
            file = self.target / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('old '+name)
        from apply_update import interpreter
        python = interpreter(self.target)
        python.parent.mkdir(parents=True)
        python.write_text('synthetic interpreter')
        self.manifest()

    def manifest(self):
        (self.source / 'SHA256SUMS.txt').write_text(''.join(hashlib.sha256((self.source/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in self.files))

    def tearDown(self): self.temp.cleanup()

    def test_package_hashes_and_target_validation(self):
        files=manifest_files(self.source)
        self.assertEqual(validate_target(self.target, files, self.source), self.target.resolve())
        self.assertIn('SHA256SUMS.txt', files)
        (self.source/'main.py').write_text('corrupted')
        with self.assertRaisesRegex(ValueError, 'checksum'): manifest_files(self.source)

    def test_update_in_place_preserves_settings_database_and_original_backup(self):
        (self.target/'config.json').write_bytes(b'private settings')
        (self.target/'studio.sqlite3').write_bytes(b'private database')
        verifier=Mock()
        backup=install(self.source,self.target,manifest_files(self.source),verifier)
        verifier.assert_called_once_with(self.target)
        self.assertEqual((self.target/'main.py').read_text(),'new main')
        self.assertEqual((backup/'main.py').read_text(),'old main.py')
        self.assertEqual((self.target/'config.json').read_bytes(),b'private settings')
        self.assertEqual((self.target/'studio.sqlite3').read_bytes(),b'private database')

    def test_update_removes_files_the_new_manifest_no_longer_lists(self):
        old = ('main.py', 'REPAIR-3.3.3.md', 'docs/history/verification.md')
        (self.target/'REPAIR-3.3.3.md').write_text('old repair notes')
        (self.target/'docs/history').mkdir(parents=True)
        (self.target/'docs/history/verification.md').write_text('archived record')
        (self.target/'personal.txt').write_text('never part of the package')
        (self.target/'SHA256SUMS.txt').write_text(''.join('a'*64+'  '+name+'\n' for name in old))
        backup = install(self.source, self.target, manifest_files(self.source), Mock())
        self.assertFalse((self.target/'REPAIR-3.3.3.md').exists())
        self.assertFalse((self.target/'docs/history/verification.md').exists())
        self.assertTrue((self.target/'personal.txt').is_file())
        self.assertEqual((backup/'REPAIR-3.3.3.md').read_text(), 'old repair notes')
        index = json.loads((backup/'restore-index.json').read_text())
        self.assertEqual(sorted(index['removed_files']), ['REPAIR-3.3.3.md', 'docs/history/verification.md'])

    def test_failed_verification_puts_the_previous_dependency_versions_back(self):
        (self.target/'requirements.txt').write_text('# pins\nPyQt6==6.10.2\npsutil==7.2.2\n')
        with patch('apply_update.installed_versions', return_value={'PyQt6': '6.9.0', 'psutil': '7.2.2'}), \
             patch('apply_update.restore_dependencies', return_value=True) as restore:
            with self.assertRaises(RuntimeError):
                install(self.source, self.target, manifest_files(self.source), Mock(side_effect=RuntimeError('failed check')))
        restore.assert_called_once_with((self.target/'.venv/Scripts/python.exe') if sys.platform == 'win32'
                                        else (self.target/'.venv/bin/python'),
                                        {'PyQt6': '6.9.0', 'psutil': '7.2.2'})
        self.assertEqual((self.target/'main.py').read_text(), 'old main.py')

    def test_update_records_the_previous_dependency_versions_without_reinstalling_on_success(self):
        (self.target/'requirements.txt').write_text('psutil==7.2.2\n')
        with patch('apply_update.installed_versions', return_value={'psutil': '7.2.2'}), \
             patch('apply_update.restore_dependencies') as restore:
            backup = install(self.source, self.target, manifest_files(self.source), Mock())
        restore.assert_not_called()
        index = json.loads((backup/'restore-index.json').read_text())
        self.assertEqual(index['dependencies_before'], {'psutil': '7.2.2'})

    def test_rollback_names_the_recovery_command_when_dependencies_cannot_be_put_back(self):
        (self.target/'requirements.txt').write_text('psutil==7.2.2\n')
        output = io.StringIO()
        with patch('apply_update.installed_versions', return_value={'psutil': '7.2.2'}), \
             patch('apply_update.restore_dependencies', return_value=False), \
             redirect_stdout(output):
            with self.assertRaises(RuntimeError):
                install(self.source, self.target, manifest_files(self.source), Mock(side_effect=RuntimeError('failed check')))
        self.assertIn('Recover-Strident.cmd', output.getvalue())

    def test_dependency_helpers_read_and_confirm_versions_in_a_clean_environment(self):
        found = installed_versions(sys.executable, ['pip', 'strident-not-installed'])
        self.assertTrue(found['pip'])
        self.assertIsNone(found['strident-not-installed'])
        environment = self.root/'cleanenv'
        run_child([sys.executable, '-m', 'venv', str(environment)], check=True, timeout=120)
        python = environment/('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
        installed = installed_versions(python, ['pip'])
        self.assertTrue(restore_dependencies(python, installed))
        self.assertFalse(restore_dependencies(python, {'pip': '0.0.0-not-a-release'}))

    def test_failed_verification_restores_files_the_update_removed(self):
        (self.target/'REPAIR-3.3.3.md').write_text('old repair notes')
        (self.target/'SHA256SUMS.txt').write_text('a'*64+'  main.py\n'+'a'*64+'  REPAIR-3.3.3.md\n')
        with self.assertRaises(RuntimeError):
            install(self.source, self.target, manifest_files(self.source), Mock(side_effect=RuntimeError('failed check')))
        self.assertEqual((self.target/'REPAIR-3.3.3.md').read_text(), 'old repair notes')
        self.assertEqual((self.target/'main.py').read_text(), 'old main.py')
        self.assertFalse((self.target/'pcs_agent/compliance.py').exists())

    def test_unusable_installed_manifest_path_stops_the_update(self):
        (self.target/'SHA256SUMS.txt').write_text('a'*64+'  ../escape.md\n')
        with self.assertRaisesRegex(ValueError, 'unusable path'):
            install(self.source, self.target, manifest_files(self.source), Mock())
        self.assertEqual((self.target/'main.py').read_text(), 'old main.py')

    def test_verification_failure_rolls_back_old_files_and_removes_only_added_source(self):
        original=(self.target/'main.py').read_bytes()
        with self.assertRaises(RuntimeError):
            install(self.source,self.target,manifest_files(self.source),Mock(side_effect=RuntimeError('failed check')))
        self.assertEqual((self.target/'main.py').read_bytes(),original)
        self.assertFalse((self.target/'pcs_agent/compliance.py').exists())
        self.assertTrue(list((self.target/'backups').glob('*/restore-index.json')))

    def test_post_copy_checks_are_integrity_imports_and_one_direct_command(self):
        calls = []
        def run(args, **kwargs):
            calls.append((' '.join(str(a) for a in args), kwargs.get('env')))
            return subprocess.CompletedProcess(args, 0, 'Verified application files: 147', '')
        with patch('apply_update.subprocess.run', side_effect=run), \
             patch('apply_update.interpreter', return_value=Path('/installed/python')):
            verify(self.target)
        commands = [command for command, _ in calls]
        self.assertTrue(any('guard_strident.py --integrity' in command for command in commands))
        self.assertTrue(any('import pcs_agent.runtime' in command for command in commands))
        self.assertTrue(any('System health' in command for command in commands))
        self.assertFalse(any('verify_app.py' in command for command in commands))
        self.assertFalse(any('diagnose_install.py' in command for command in commands))
        headless = [env for command, env in calls
                    if 'import pcs_agent.runtime' in command or 'System health' in command]
        self.assertEqual(len(headless), 2)
        for env in headless:
            self.assertEqual(env['QT_QPA_PLATFORM'], 'offscreen')
            self.assertEqual([name for name in env if name.upper().startswith(('PYTHON', 'QT_'))],
                             ['QT_QPA_PLATFORM'])

    def test_running_app_is_closed_only_after_agreement(self):
        with patch('apply_update.running_processes',
                   side_effect=[[{'pid': 41, 'command': 'guard_strident.py --child'}], []]), \
             patch('apply_update.close_processes', return_value=[]) as close, \
             redirect_stdout(io.StringIO()) as output:
            check_not_running(self.target, ask=lambda prompt: 'y', interactive=True)
        close.assert_called_once_with(self.target, [41])
        self.assertIn('PID 41', output.getvalue())
        self.assertIn('Unsaved work', output.getvalue())

    def test_running_app_is_not_closed_without_agreement(self):
        with patch('apply_update.running_processes', return_value=[{'pid': 41, 'command': 'main.py'}]), \
             patch('apply_update.close_processes') as close:
            with self.assertRaisesRegex(RuntimeError, 'PID 41'):
                check_not_running(self.target, ask=lambda prompt: '', interactive=True)
        close.assert_not_called()

    def test_scripted_update_stops_instead_of_prompting(self):
        with patch('apply_update.running_processes', return_value=[{'pid': 41, 'command': 'main.py'}]), \
             patch('apply_update.close_processes') as close:
            with self.assertRaisesRegex(RuntimeError, 'Close Strident'):
                check_not_running(self.target, ask=lambda prompt: self.fail('prompted'), interactive=False)
        close.assert_not_called()

    def test_the_launch_guard_child_counts_as_a_running_app(self):
        (self.target / 'guard_strident.py').write_text('import time\ntime.sleep(20)\n', encoding='utf-8')
        child = popen_child([sys.executable, str(self.target / 'guard_strident.py'), '--child'],
                            cwd=self.target)
        try:
            found = []
            with patch('apply_update.interpreter', return_value=Path(sys.executable)):
                for _ in range(10):
                    found = running_processes(self.target)
                    if any(item['pid'] == child.pid for item in found):
                        break
                    time.sleep(0.2)
            self.assertIn(child.pid, [item['pid'] for item in found])
        finally:
            # The venv's python.exe is a launcher that starts the real interpreter as its own
            # child, so killing the Popen pid alone can leave that interpreter running with
            # guard_strident.py and this folder still open behind it, which is what made
            # tearDown fail with WinError 32. The shared helper kills the whole tree.
            kill_tree(child)

    def test_new_source_folder_cannot_be_mistaken_for_existing_installation(self):
        with self.assertRaisesRegex(ValueError,'extracted update'): validate_target(self.source,self.files,self.source)

    def test_private_or_external_paths_cannot_be_in_the_update(self):
        for relative in ('config.json','.env','backups/private.txt','../escape.py'):
            with self.subTest(relative=relative):
                (self.source/'SHA256SUMS.txt').write_text('a'*64+'  '+relative+'\n')
                with self.assertRaises(ValueError): manifest_files(self.source)

    def test_target_source_symlink_and_backup_symlink_cannot_escape(self):
        outside=self.root/'outside'; outside.mkdir()
        (self.target/'pcs_agent/runtime.py').unlink()
        (self.target/'pcs_agent/runtime.py').symlink_to(outside/'runtime.py')
        with self.assertRaises(ValueError):validate_target(self.target,self.files,self.source)
        (self.target/'backups').symlink_to(outside,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'outside'):install(self.source,self.target,self.files,Mock())
        self.assertEqual(list(outside.iterdir()),[])

    def test_shipped_package_manifest_and_path_policy_cover_the_real_layout(self):
        root = Path(__file__).resolve().parent.parent
        files = manifest_files(root)
        self.assertIn('Install-Strident.command', files)
        self.assertIn('diagnostics/check_startup.py', files)
        for relative in ('Install-Strident.command', '.gitignore', 'diagnostics/check_startup.py'):
            self.assertTrue(source_path_allowed(relative), relative)
        for relative in ('.gitattributes', '.github/workflows/verify.yml',
                         '.devcontainer/devcontainer.json', 'Install-Strident.cmd.cpgz',
                         'web/other.js', 'backups/private.txt', 'config.json'):
            self.assertFalse(source_path_allowed(relative), relative)

    def test_diagnostic_identifies_actual_local_build_and_explicit_route_without_inference(self):
        config=validate({'model':'qwen3.5:2b'})
        with patch('diagnose_install.Ollama') as model:
            result=installation_report(command='Check compliance',config=config)
        model.assert_not_called()
        self.assertEqual(result['version'],__import__('pcs_agent').__version__)
        self.assertEqual(result['route'],'compliance checks')
        self.assertFalse(result['will_call_ollama'])
        self.assertIn('no automatic GitHub sync',result['source_origin'])
        self.assertTrue(result['settings_file'].endswith('config.json'))
        self.assertEqual(result['data_dir'],config['data_dir'])
        self.assertEqual(result['workspace'],config['workspace'])
        self.assertNotIn('command',result)
        self.assertEqual(installation_report(command='Hello',config=config)['route'],'model')

    def test_model_diagnostic_reports_failure_without_changing_configuration(self):
        config=validate({'model':'qwen3.5:2b'})
        original=dict(config)
        client=Mock()
        client.inspect.return_value={'version':'test','models':[]}
        client.json.return_value={'models':[{'name':'qwen3.5:2b','size':1,'size_vram':0}]}
        with patch('diagnose_install.Ollama',return_value=client), patch('diagnose_ollama.run_check',return_value={'ok':False,'error':'Response timed out'}) as probe:
            result=collect_model_evidence(config)
        self.assertFalse(result['model_probe']['ok'])
        self.assertEqual(config,original)
        self.assertEqual(probe.call_args.args[0]['model'],'qwen3.5:2b')


    def test_shortcut_folder_comes_from_the_launcher_or_working_directory(self):
        script = self.root / 'installed' / 'Launch-Strident.cmd'
        self.assertEqual(shortcut_folder('/d /s /c ""' + str(script) + '""', ''), script.parent)
        self.assertEqual(shortcut_folder('', str(self.root)), self.root)
        self.assertIsNone(shortcut_folder('', ''))

    def test_shortcut_check_leaves_a_matching_shortcut_alone(self):
        moved = []
        with redirect_stdout(io.StringIO()) as output:
            ensure_desktop_shortcut(
                self.target, ask=lambda prompt: self.fail('prompted'), interactive=True, windows=True,
                reader=lambda: {'exists': True, 'working_directory': str(self.target),
                                'arguments': '/d /s /c ""' + str(self.target / 'Launch-Strident.cmd') + '""'},
                retarget=moved.append)
        self.assertEqual(moved, [])
        self.assertIn('already starts this folder', output.getvalue())

    def test_shortcut_check_offers_to_retarget_an_old_folder(self):
        old = self.root / 'old'
        prompts, moved = [], []
        with redirect_stdout(io.StringIO()) as output:
            ensure_desktop_shortcut(
                self.target, ask=lambda prompt: prompts.append(prompt) or 'y', interactive=True, windows=True,
                reader=lambda: {'exists': True, 'working_directory': str(old),
                                'arguments': '/d /s /c ""' + str(old / 'Launch-Strident.cmd') + '""'},
                retarget=moved.append)
        self.assertEqual([Path(path).resolve() for path in moved], [self.target.resolve()])
        self.assertEqual(len(prompts), 1)
        self.assertIn('not the folder just updated', output.getvalue())
        self.assertIn(str(old), output.getvalue())
        self.assertIn('Desktop shortcut now starts this folder', output.getvalue())

    def test_shortcut_check_respects_a_no_and_a_scripted_update(self):
        old = self.root / 'old'
        details = {'exists': True, 'working_directory': str(old),
                   'arguments': '/d /s /c ""' + str(old / 'Launch-Strident.cmd') + '""'}
        moved = []
        with redirect_stdout(io.StringIO()) as output:
            ensure_desktop_shortcut(self.target, ask=lambda prompt: 'n', interactive=True, windows=True,
                                    reader=lambda: details, retarget=moved.append)
        self.assertEqual(moved, [])
        self.assertIn('Create-Desktop-Shortcut.cmd', output.getvalue())
        with redirect_stdout(io.StringIO()) as output:
            ensure_desktop_shortcut(self.target, ask=lambda prompt: self.fail('prompted'),
                                    interactive=False, windows=True, reader=lambda: details,
                                    retarget=moved.append)
        self.assertEqual(moved, [])
        self.assertIn('Create-Desktop-Shortcut.cmd', output.getvalue())

    def test_shortcut_check_offers_to_create_a_missing_shortcut(self):
        moved = []
        with redirect_stdout(io.StringIO()):
            ensure_desktop_shortcut(self.target, ask=lambda prompt: 'yes', interactive=True, windows=True,
                                    reader=lambda: {'exists': False}, retarget=moved.append)
        self.assertEqual([Path(path).resolve() for path in moved], [self.target.resolve()])

    def test_shortcut_failure_leaves_the_completed_update_alone(self):
        old = self.root / 'old'
        details = {'exists': True, 'working_directory': str(old),
                   'arguments': '/d /s /c ""' + str(old / 'Launch-Strident.cmd') + '""'}
        def deny(_target): raise RuntimeError('Access denied')
        with redirect_stdout(io.StringIO()) as output:
            ensure_desktop_shortcut(self.target, ask=lambda prompt: 'y', interactive=True, windows=True,
                                    reader=lambda: details, retarget=deny)
        self.assertIn('could not be retargeted', output.getvalue())
        self.assertIn('Create-Desktop-Shortcut.cmd', output.getvalue())


if __name__ == '__main__': unittest.main()
