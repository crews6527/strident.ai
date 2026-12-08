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
from apply_update import (MANIFEST, RELEASE_KEY, RELEASE_KEYS, SIGNATURE, check_signature, install,
                          manifest_files, release_key, release_keys, shipped_file, signature_ok,
                          signature_key, source_path_allowed)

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
# A second 2048-bit key, also created for these tests only, standing in for a successor key.
SECOND_MODULUS = int(
    'a87a55858e7c3e9ceea5d4a06963d13dc0b2bb7cbb9822be1cadb564514c893b688bd0b340fb1600'
    '445670486c479c1558fa4fc8cd5a0e95eb98706cb81690f123e278a4abbfe701a3fa442d1ed2c846'
    'd76ac40f5c565086c2bf306aa3c0dcce5d640b2d8bb390a08dca744c6e517e8c4264b2bd8f8684a8'
    '005ca2d26688e211dca6e71483d6ea9b639a1e8694843302e9de1d56580e244d8ad452bc2ff77a6d'
    'f2631139e4720972678102a9853cafe2a10124c028b72843c8c39a1ed52b1416b997301790d86991'
    '679c0b907715af6403c016cd96b9b9f7bdb9b620a194925aeb6dd979e81a1ad896e836b5123664a6'
    '97f21b7632d0dceab6755d0972504d31', 16)
SECOND_PRIVATE_EXPONENT = int(
    '9a4d88bc4c9680660cb076c000263a827b55771fb35490255c70c01c43d57c2e9bfec9c312f5a3dd'
    'd4b8f217728c5768b9d86f70329b93963d739d2c05a22d579d8d12ff8689b8d228d3d2d31c52e2b8'
    'f71cc2ba6ad066ea35bd1363e7dc809ec4ac170cbcd155d9a66351069b572a36ddac0a8450ca5bfe'
    'de6df9760810c0332d37ad13692d89a9ff272e25bd3ab76ded516ae9e9692013faac154575a17440'
    '5d781399ce6acb98c471fce071036b0c0c103181fdd41b7cda0d147650301ea207161ebf33a6eafa'
    '3c75d260b4afb4c2cda9ae4018d63ac560719afafa06cd639a1975dc45e2b0344eba38b0574a9686'
    '808c5b537a13c0727a271b21fd328aed', 16)
# A 512-bit modulus: large enough to sign with, too small to be a release key.
WEAK_MODULUS = int(
    '9687dcb3a0a1050b4dd442f608ace1495b504d3becee3776f2f286bdb5776666'
    'be5aa63dfbbfffe263a4c8dd7459ae3f8be3cfb2f064d9207b2b5bff365fafc9', 16)
DIGEST_INFO = bytes.fromhex('3031300d060960864801650304020105000420')
FILES = {'main.py': 'main', 'Launch-Strident.cmd': 'launcher', 'pcs_agent/runtime.py': 'runtime',
         'pcs_agent/compliance.py': 'checker', 'requirements.txt': 'pins', 'verify_app.py': 'checks'}


def sign(manifest_bytes, key_id='test-release-1', modulus=MODULUS, private=PRIVATE_EXPONENT):
    """RSA PKCS#1 v1.5 SHA-256 signature, the shape Sign-Release.ps1 writes."""
    size = (modulus.bit_length() + 7) // 8
    padding = b'\x00\x01' + b'\xff' * (size - 3 - len(DIGEST_INFO) - 32) + b'\x00'
    block = padding + DIGEST_INFO + hashlib.sha256(manifest_bytes).digest()
    raw = pow(int.from_bytes(block, 'big'), private, modulus).to_bytes(size, 'big')
    return {'algorithm': 'rsa-sha256', 'key_id': key_id,
            'signature': base64.b64encode(raw).decode('ascii')}


def public_key(modulus=MODULUS, key_id='test-release-1'):
    """The public half of a test key, in the shape both key files use."""
    return {'algorithm': 'rsa-sha256', 'key_id': key_id, 'n': '%x' % modulus, 'e': EXPONENT}


def write_manifest(folder, files=FILES):
    """A manifest over the test files plus whichever key files are present."""
    names = list(files)
    for extra in (RELEASE_KEY, RELEASE_KEYS):
        if (folder/extra).is_file() and extra not in names:
            names.append(extra)
    lines = [hashlib.sha256((folder/name).read_bytes()).hexdigest() + '  ' + name for name in names]
    (folder/MANIFEST).write_text('\n'.join(lines) + '\n', encoding='ascii')


def write_tree(folder, files=FILES):
    for name, body in files.items():
        path = folder/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    write_manifest(folder)
    return folder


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


class KeySetTests(unittest.TestCase):
    """A trusted key set lets a successor key take over from the key that installed it."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.package = write_tree(self.root/'package')
        self.installed = self.root/'installed'
        self.installed.mkdir()

    def tearDown(self): self.temp.cleanup()

    def write_set(self, folder, *keys):
        (folder/RELEASE_KEYS).write_text(
            json.dumps({'algorithm': 'rsa-sha256', 'keys': list(keys)}), encoding='utf-8')
        if (folder/MANIFEST).is_file():
            write_manifest(folder)

    def publish(self, folder, key_id='test-release-1', modulus=MODULUS, private=PRIVATE_EXPONENT):
        (folder/RELEASE_KEY).write_text(json.dumps(public_key(modulus, key_id)), encoding='utf-8')
        if (folder/MANIFEST).is_file():
            write_manifest(folder)
            (folder/SIGNATURE).write_text(
                json.dumps(sign((folder/MANIFEST).read_bytes(), key_id, modulus, private)),
                encoding='utf-8')

    def test_a_folder_with_only_the_single_key_file_trusts_that_one_key(self):
        self.publish(self.installed)
        self.assertEqual([key['key_id'] for key in release_keys(self.installed)], ['test-release-1'])
        self.assertEqual(release_keys(self.root/'nothing-published-yet'), [])

    def test_an_unusable_key_set_is_refused(self):
        documents = ({'keys': []}, {'keys': [public_key(), public_key()]}, {},
                     {'keys': [public_key(modulus=WEAK_MODULUS)]})
        for document in documents:
            with self.subTest(document=document):
                (self.package/RELEASE_KEYS).write_text(json.dumps(document), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'release_keys\\.json'):
                    release_keys(self.package)

    def test_a_successor_key_is_accepted_when_the_installed_set_lists_it(self):
        self.write_set(self.package, public_key(), public_key(SECOND_MODULUS, 'test-release-2'))
        self.publish(self.package, 'test-release-2', SECOND_MODULUS, SECOND_PRIVATE_EXPONENT)
        self.write_set(self.installed, public_key(), public_key(SECOND_MODULUS, 'test-release-2'))
        self.assertEqual(check_signature(self.package, release_keys(self.installed)), 'test-release-2')

    def test_an_installation_that_only_has_the_old_key_refuses_the_successor(self):
        self.publish(self.package, 'test-release-2', SECOND_MODULUS, SECOND_PRIVATE_EXPONENT)
        self.publish(self.installed)
        with self.assertRaisesRegex(ValueError, 'altered'):
            check_signature(self.package, release_keys(self.installed))

    def test_the_key_change_release_carries_the_set_and_then_the_successor_signs(self):
        write_tree(self.installed)
        self.publish(self.installed)  # an installation made before rotation: key 1 alone
        self.write_set(self.package, public_key(), public_key(SECOND_MODULUS, 'test-release-2'))
        self.publish(self.package)    # the bridge release, signed by the key installs already trust
        install(self.package, self.installed, manifest_files(self.package), lambda target: None)
        self.assertEqual([key['key_id'] for key in release_keys(self.installed)],
                         ['test-release-1', 'test-release-2'])
        self.assertEqual((self.installed/RELEASE_KEYS).is_file(), True)
        self.publish(self.package, 'test-release-2', SECOND_MODULUS, SECOND_PRIVATE_EXPONENT)
        self.assertEqual(check_signature(self.package, release_keys(self.installed)), 'test-release-2')
        install(self.package, self.installed, manifest_files(self.package), lambda target: None)
        self.assertEqual(check_signature(self.package, release_keys(self.installed)), 'test-release-2')

    def test_a_package_cannot_publish_a_key_it_brought_along(self):
        self.write_set(self.installed, public_key())
        self.write_set(self.package, public_key(), public_key(SECOND_MODULUS, 'attacker-key'))
        self.publish(self.package, 'attacker-key', SECOND_MODULUS, SECOND_PRIVATE_EXPONENT)
        with self.assertRaisesRegex(ValueError, 'altered'):
            check_signature(self.package, release_keys(self.installed))

    def test_a_key_set_alone_still_makes_a_signature_mandatory(self):
        self.write_set(self.package, public_key())
        with self.assertRaisesRegex(ValueError, 'not signed'):
            manifest_files(self.package)
        self.publish(self.package)
        self.write_set(self.package, public_key())
        self.publish(self.package)
        self.assertEqual(check_signature(self.package), 'test-release-1')

    def test_one_trusted_key_can_still_be_passed_as_a_dict(self):
        self.publish(self.package)
        self.assertEqual(check_signature(self.package, release_key(self.package)), 'test-release-1')
        signature = json.loads((self.package/SIGNATURE).read_text())
        self.assertEqual(signature_key((self.package/MANIFEST).read_bytes(), signature,
                                       release_key(self.package)), release_key(self.package))
        self.assertIsNone(signature_key(b'other bytes', signature, [release_key(self.package)]))

    def test_manifest_tool_accepts_a_signature_from_any_listed_key(self):
        self.write_set(self.package, public_key(), public_key(SECOND_MODULUS, 'test-release-2'))
        self.publish(self.package, 'test-release-2', SECOND_MODULUS, SECOND_PRIVATE_EXPONENT)
        self.assertEqual(verify_manifest.signature_problems(self.package), [])

    def test_manifest_tool_reports_a_current_key_the_set_does_not_list(self):
        self.write_set(self.package, public_key(SECOND_MODULUS, 'test-release-2'))
        self.publish(self.package)
        self.assertIn('release_key.json names key', ' '.join(verify_manifest.signature_problems(self.package)))

    def test_manifest_tool_names_the_key_set_when_the_signature_is_missing(self):
        self.write_set(self.package, public_key())
        (self.package/RELEASE_KEY).write_text(json.dumps(public_key()), encoding='utf-8')
        write_manifest(self.package)
        self.assertIn('release_keys.json is committed but SHA256SUMS.sig is missing',
                      ' '.join(verify_manifest.signature_problems(self.package)))


if __name__ == '__main__':
    unittest.main()
