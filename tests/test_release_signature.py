"""The release signature that stops a replaced download from shipping its own manifest.

The key below is a 2048-bit test key created for these tests only; its private exponent is
here on purpose and has no relationship to any released package.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import apply_update
import verify_manifest
from apply_update import (MANIFEST, RELEASE_KEY, SIGNATURE, check_signature, manifest_files,
                          release_key, shipped_file, signature_ok, source_path_allowed)

MODULUS = int(
    'cc997e9b4127e64641150ba379d73ecce9e3af5b0700f36690363132b7c4ef031b3302bd28cb748e'
    'af46c8df5f934946204d5d9b96a3ead6b45122bfc6e031928b3ee13e44344a76dc3655d9fcf945c2'
    'a73bc3c99f86a92690b3a33ad0ab1d8fba053b16a4d9c9405b5fcfa650f681b24176c1bceff79462'
    '8248955d0c8c32c4eb27b450d16bd67808d15f748b9349a124e972d4fecd5cb001da6840e4116617'
    '0f562449093e109418993688a99ac47cd0ab9f33096d95ef7290f64a22238d83eed0d4d38167bef7'
    '67430eff1473fe2d2be9cbdf332ae6f2ded75fde698a91f48d1af7b5cab18dbb5b05f7c2f900ddfc'
    '782a19c462ff94cafe6b0072c3f5c509', 16)
PRIVATE_EXPONENT = int(
    '1657b5c2750b4b2385646bb4b2afbd79299a765209b202228361939e4f00a7bc2e5a73f45db1d81c'
    'e3c9a6527450b479feb98c1d1b4673b4f6147d27b5ab52668723bafbae7d8a5b300193fefdd7e7d5'
    '11a79e6214746360e580e4749e086dae3e1967a239a6d9ca18205e9ff22bf52e56e545d360de27bb'
    '59305d753f9348d0d3ae5eba4c09d9baa86e34c8b3ff4ead7f55fc1a41ee63bbe4c4971993c87bcc'
    '73c5bf2a4d775e7b2bfdeb56381f4d450df8a76544c61b4346be2a3a556b6b2696d103401ff91aff'
    '6bf3a3c9c9c280ec4ede5b3add28a42d6e1e25133d0f004993ebf70a7721ea0a0faafb59243f839d'
    '7b5dd4e2de3ddebbf5deb6c70bfa054d', 16)
EXPONENT = 65537
# A 512-bit modulus: large enough to sign with, too small to be a release key.
WEAK_MODULUS = int(
    '9687dcb3a0a1050b4dd442f608ace1495b504d3becee3776f2f286bdb5776666'
    'be5aa63dfbbfffe263a4c8dd7459ae3f8be3cfb2f064d9207b2b5bff365fafc9', 16)
DIGEST_INFO = bytes.fromhex('3031300d060960864801650304020105000420')
FILES = {'main.py': 'main', 'Launch-Strident.cmd': 'launcher', 'pcs_agent/runtime.py': 'runtime',
         'pcs_agent/compliance.py': 'checker', 'requirements.txt': 'pins', 'verify_app.py': 'checks'}


def sign(manifest_bytes, key_id='test-release-1'):
    """RSA PKCS#1 v1.5 SHA-256 signature, the shape Sign-Release.ps1 writes."""
    size = (MODULUS.bit_length() + 7) // 8
    padding = b'\x00\x01' + b'\xff' * (size - 3 - len(DIGEST_INFO) - 32) + b'\x00'
    block = padding + DIGEST_INFO + hashlib.sha256(manifest_bytes).digest()
    raw = pow(int.from_bytes(block, 'big'), PRIVATE_EXPONENT, MODULUS).to_bytes(size, 'big')
    return {'algorithm': 'rsa-sha256', 'key_id': key_id,
            'signature': base64.b64encode(raw).decode('ascii')}


class ReleaseSignatureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        # Windows spells TEMP in upper case; the updater answers with the resolved path.
        self.root = Path(self.temp.name).resolve()
        self.package = self.root/'package'
        for name, body in FILES.items():
            path = self.package/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        self.write_manifest()

    def tearDown(self): self.temp.cleanup()

    def write_manifest(self):
        lines = [hashlib.sha256((self.package/name).read_bytes()).hexdigest() + '  ' + name
                 for name in FILES]
        (self.package/MANIFEST).write_text('\n'.join(lines) + '\n', encoding='ascii')

    def publish_key(self, key_id='test-release-1', modulus=MODULUS):
        (self.package/RELEASE_KEY).write_text(json.dumps(
            {'algorithm': 'rsa-sha256', 'key_id': key_id, 'n': '%x' % modulus, 'e': EXPONENT}),
            encoding='utf-8')

    def publish_signature(self, key_id='test-release-1'):
        (self.package/SIGNATURE).write_text(
            json.dumps(sign((self.package/MANIFEST).read_bytes(), key_id)), encoding='utf-8')

    def test_unsigned_package_is_unchanged_while_no_key_is_published(self):
        files = manifest_files(self.package)
        self.assertIsNone(release_key(self.package))
        self.assertNotIn(SIGNATURE, files)
        self.assertIsNone(check_signature(self.package))
        self.assertIn('SHA256SUMS.txt', files)

    def test_signed_package_is_accepted_and_ships_its_signature(self):
        self.publish_key(); self.publish_signature()
        files = manifest_files(self.package)
        self.assertEqual(check_signature(self.package), 'test-release-1')
        self.assertIn(SIGNATURE, files)
        self.assertTrue(source_path_allowed(SIGNATURE))
        self.assertFalse(shipped_file(SIGNATURE))
        self.assertFalse(shipped_file(MANIFEST))

    def test_manifest_changed_after_signing_is_refused(self):
        self.publish_key(); self.publish_signature()
        (self.package/'pcs_agent/compliance.py').write_text('tampered')
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'altered'):
            manifest_files(self.package)

    def test_package_with_a_key_but_no_signature_is_refused(self):
        self.publish_key()
        with self.assertRaisesRegex(ValueError, 'not signed'):
            manifest_files(self.package)
        with self.assertRaisesRegex(ValueError, 'not signed'):
            check_signature(self.package, release_key(self.package))

    def test_signature_from_another_key_is_refused(self):
        self.publish_key('test-release-1'); self.publish_signature('strident-release-9')
        with self.assertRaisesRegex(ValueError, 'altered'):
            manifest_files(self.package)

    def test_signature_of_a_different_manifest_is_refused(self):
        self.publish_key(); self.publish_signature()
        signature = json.loads((self.package/SIGNATURE).read_text())
        self.assertFalse(signature_ok(b'other manifest', signature, release_key(self.package)))

    def test_key_below_the_minimum_modulus_is_refused(self):
        self.publish_key(modulus=WEAK_MODULUS)
        with self.assertRaisesRegex(ValueError, 'at least 2048 bits'):
            release_key(self.package)
        self.assertEqual(apply_update.MIN_MODULUS_BITS, 2048)

    def test_installed_key_refuses_a_package_that_is_unsigned(self):
        # No key and no signature in the package, but the installation already expects one.
        installed = self.root/'installed'
        installed.mkdir()
        self.publish_key()
        (installed/RELEASE_KEY).write_text((self.package/RELEASE_KEY).read_text(), encoding='utf-8')
        (self.package/RELEASE_KEY).unlink()
        self.assertIsNone(release_key(self.package))
        with self.assertRaisesRegex(ValueError, 'not signed'):
            apply_update.install(self.package, installed, FILES, lambda target: None)
        self.assertFalse((installed/'main.py').exists())

    def test_installed_key_accepts_a_package_it_signed_and_refuses_another_key(self):
        self.publish_key(); self.publish_signature()
        installed = self.root/'installed'
        installed.mkdir()
        (installed/RELEASE_KEY).write_text((self.package/RELEASE_KEY).read_text(), encoding='utf-8')
        self.assertEqual(check_signature(self.package, release_key(installed)), 'test-release-1')
        # A replaced download: its own key and its own signature over its own manifest.
        other = self.root/'other'
        other.mkdir()
        for name in FILES:
            path = other/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('replaced ' + name)
        lines = [hashlib.sha256((other/name).read_bytes()).hexdigest() + '  ' + name for name in FILES]
        (other/MANIFEST).write_text('\n'.join(lines) + '\n', encoding='ascii')
        (other/RELEASE_KEY).write_text(json.dumps(
            {'algorithm': 'rsa-sha256', 'key_id': 'attacker-key', 'n': '%x' % MODULUS, 'e': EXPONENT}))
        (other/SIGNATURE).write_text(json.dumps(
            dict(sign((other/MANIFEST).read_bytes()), key_id='attacker-key')))
        with self.assertRaisesRegex(ValueError, 'altered'):
            check_signature(other, release_key(installed))

    def test_delegation_hands_the_update_to_the_installed_copy(self):
        installed = self.root/'installed'
        installed.mkdir()
        (installed/'apply_update.py').write_text('# verifier that supports --source\n')
        python = apply_update.interpreter(installed)
        python.parent.mkdir(parents=True)
        python.write_text('')
        seen = []

        class Done:
            returncode = 0

        def runner(argv, cwd, env):
            seen.append((argv, cwd, dict(env)))
            return Done()

        previous = os.environ.get('PYTHONPATH')
        os.environ['PYTHONPATH'] = '/tmp/should-not-reach-the-installed-updater'
        try:
            self.assertEqual(apply_update.delegate_update(installed, self.package, runner), 0)
        finally:
            if previous is None: os.environ.pop('PYTHONPATH', None)
            else: os.environ['PYTHONPATH'] = previous
        argv, cwd, env = seen[0]
        self.assertEqual(argv, [str(python), str((installed/'apply_update.py').resolve()),
                                '--target', str(installed.resolve()),
                                '--source', str(self.package.resolve())])
        self.assertEqual(cwd, str(installed.resolve()))
        self.assertNotIn('PYTHONPATH', env)

    def test_delegation_refuses_an_installation_that_cannot_verify(self):
        installed = self.root/'installed'
        installed.mkdir()
        python = apply_update.interpreter(installed)
        python.parent.mkdir(parents=True)
        python.write_text('')
        with self.assertRaisesRegex(ValueError, 'Recover-Strident.cmd'):
            apply_update.delegate_update(installed, self.package, lambda *a, **k: None)
        (installed/'apply_update.py').write_text('# older updater without the package option\n')
        with self.assertRaisesRegex(ValueError, 'predates'):
            apply_update.delegate_update(installed, self.package, lambda *a, **k: None)

    def test_manifest_tool_allows_an_unsigned_repository_before_a_key_exists(self):
        self.assertEqual([], verify_manifest.signature_problems(self.package))

    def test_manifest_tool_reports_a_committed_key_without_a_signature(self):
        self.publish_key()
        self.assertIn('SHA256SUMS.sig is missing', ' '.join(verify_manifest.signature_problems(self.package)))

    def test_manifest_tool_reports_a_signature_over_other_bytes(self):
        self.publish_key()
        self.publish_signature()
        (self.package/MANIFEST).write_text((self.package/MANIFEST).read_text() + '\n', encoding='ascii')
        self.assertIn('does not verify', ' '.join(verify_manifest.signature_problems(self.package)))

    def test_manifest_tool_accepts_a_matching_signature(self):
        self.publish_key()
        self.publish_signature()
        self.assertEqual([], verify_manifest.signature_problems(self.package))

    def test_ci_report_names_a_signature_problem_not_a_stale_manifest(self):
        self.publish_key()
        stream = io.StringIO()
        self.assertTrue(verify_manifest.report_signature_problems(self.package, stream))
        report = stream.getvalue()
        self.assertIn(verify_manifest.SIGNATURE_HEADING, report)
        self.assertIn('must carry a matching SHA256SUMS.sig', report)
        self.assertIn('SHA256SUMS.sig is missing', report)
        self.assertNotIn('out of date', report)

    def test_ci_report_is_silent_when_the_signature_verifies(self):
        self.publish_key()
        self.publish_signature()
        stream = io.StringIO()
        self.assertFalse(verify_manifest.report_signature_problems(self.package, stream))
        self.assertEqual('', stream.getvalue())

    def test_manifest_tool_refuses_a_committed_key_under_2048_bits(self):
        self.publish_key(modulus=WEAK_MODULUS)
        self.publish_signature()
        self.assertIn('2048', ' '.join(verify_manifest.signature_problems(self.package)))

    def test_unusable_key_file_is_reported(self):
        (self.package/RELEASE_KEY).write_text('{"algorithm": "rsa-sha256", "key_id": "x"}')
        with self.assertRaisesRegex(ValueError, 'usable public key'):
            release_key(self.package)


if __name__ == '__main__':
    unittest.main()
