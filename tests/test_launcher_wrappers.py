import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
# command: (file that must be beside it, the line that starts the real work)
WRAPPERS = {
    'Create-Desktop-Shortcut.cmd': ('Create-Desktop-Shortcut.ps1', 'powershell.exe'),
    'Install-Strident.cmd': ('Install-Strident.ps1', 'powershell.exe'),
    'Recover-Strident.cmd': ('Recover-Strident.ps1', 'powershell.exe'),
    'Launch-Strident.cmd': ('guard_strident.py', '.venv\\Scripts\\python.exe'),
    'Apply-Strident-Update.cmd': ('apply_update.py', 'py -3.12 apply_update.py'),
}


class LauncherWrapperTests(unittest.TestCase):
    def test_each_wrapper_checks_for_its_companion_before_starting_work(self):
        for command, (companion, start) in WRAPPERS.items():
            with self.subTest(command=command):
                text = (REPO / command).read_text(encoding='ascii')
                guard = text.index('if not exist "%~dp0' + companion + '"')
                self.assertLess(guard, text.index(start))
                self.assertIn('Extract the whole ZIP', text)

    @unittest.skipUnless(os.name == 'nt', 'cmd.exe wrapper test')
    def test_wrapper_extracted_alone_says_to_extract_the_zip(self):
        with tempfile.TemporaryDirectory() as folder:
            for command, (companion, _) in WRAPPERS.items():
                with self.subTest(command=command):
                    target = Path(folder) / command
                    shutil.copyfile(REPO / command, target)
                    result = subprocess.run(['cmd', '/c', str(target)],
                                            stdin=subprocess.DEVNULL, capture_output=True,
                                            text=True, timeout=20)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn('This is not a complete Strident folder: ' + companion,
                                  result.stdout)
                    self.assertIn('Extract the whole ZIP', result.stdout)


if __name__ == '__main__':
    unittest.main()
