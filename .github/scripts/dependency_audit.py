"""Generate docs/dependency-audit.json from a real pip-audit run, or check that it still matches.

    python .github/scripts/dependency_audit.py           # audit requirements.txt and write the record
    python .github/scripts/dependency_audit.py --check   # fail without writing if the record would change

This lives under .github/ because it is repository-only tooling: verify_manifest.py keeps the
directory out of SHA256SUMS.txt, and guard_strident.py only scans the application root and
pcs_agent/ for unexpected modules, so an installed copy neither ships nor requires pip-audit.

The record is pip-audit's own JSON ("dependencies" in requirements.txt order, each with "name",
"version" and "vulns", plus "fixes"), so the file is regenerated and diffed instead of hand-edited.
requirements.txt is the complete pinned runtime set, so the audit runs with --no-deps and its
result must name exactly those pins: a dependency added to the file, or a pin moved without
regenerating the record, fails --check.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ROOT / 'requirements.txt'
RECORD = ROOT / 'docs' / 'dependency-audit.json'
PIN = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9][^\s;#]+)$')


def pins(path=REQUIREMENTS):
    """The exact name==version pins in requirements.txt, in file order, lowercased."""
    found = {}
    try:
        lines = Path(path).read_text(encoding='utf-8').splitlines()
    except OSError as error:
        raise SystemExit('Could not read %s: %s' % (path, error)) from None
    for number, line in enumerate(lines, 1):
        text = line.split('#', 1)[0].strip()
        if not text:
            continue
        match = PIN.match(text)
        if not match:
            raise SystemExit('%s line %d is not an exact name==version pin: %r'
                             % (Path(path).name, number, line))
        name, version = match.group(1).lower(), match.group(2)
        if name in found:
            raise SystemExit('%s pins %s twice' % (Path(path).name, name))
        found[name] = version
    if not found:
        raise SystemExit('%s pins nothing to audit' % Path(path).name)
    return found


def run_audit():
    """Run pip-audit over the pins. Returns (payload, vulnerabilities, detail)."""
    command = [sys.executable, '-m', 'pip_audit',
               '--requirement', str(REQUIREMENTS),
               '--no-deps', '--strict',
               '--format', 'json', '--progress-spinner', 'off']
    try:
        run = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True,
                             encoding='utf-8', errors='replace')
    except OSError as error:
        raise SystemExit('Could not start pip-audit: %s' % error) from None
    if not run.stdout.strip():
        detail = (run.stderr or '').strip() or 'pip-audit printed nothing'
        if 'No module named' in detail:
            raise SystemExit('pip-audit is not installed in this Python (%s). Install the version '
                             'the audit workflow pins: python -m pip install pip-audit==2.10.1'
                             % detail.splitlines()[-1].strip())
        raise SystemExit('pip-audit did not report a result (exit %d): %s'
                         % (run.returncode, detail))
    try:
        payload = json.loads(run.stdout)
    except ValueError as error:
        raise SystemExit('pip-audit did not print usable JSON: %s' % error) from None
    return payload, run.returncode, (run.stderr or '').strip()


def record(payload, expected):
    """The committed record for one audit: the pins in file order, with pip-audit's findings."""
    dependencies = payload.get('dependencies')
    if not isinstance(dependencies, list):
        raise SystemExit('pip-audit reported no dependency list, so no record can be written')
    reported = {}
    for entry in dependencies:
        try:
            name = str(entry['name']).lower()
            version = str(entry['version'])
            vulns = entry['vulns']
        except (KeyError, TypeError):
            raise SystemExit('pip-audit reported a dependency without name, version and vulns: %r'
                             % (entry,)) from None
        if not isinstance(vulns, list):
            raise SystemExit('pip-audit reported %s without a vulnerability list' % name)
        if name in reported:
            raise SystemExit('pip-audit reported %s twice' % name)
        reported[name] = {'name': name, 'version': version, 'vulns': vulns}

    missing = sorted(set(expected) - set(reported))
    extra = sorted(set(reported) - set(expected))
    if missing or extra:
        raise SystemExit('The audit did not cover exactly the pinned requirements: '
                         + ', '.join(['not audited: ' + name for name in missing]
                                     + ['audited but not pinned: ' + name for name in extra]))
    for name, version in expected.items():
        if reported[name]['version'] != version:
            raise SystemExit('pip-audit audited %s %s, but requirements.txt pins %s'
                             % (name, reported[name]['version'], version))
    return {'dependencies': [reported[name] for name in expected],
            'fixes': payload.get('fixes', [])}


def render(payload):
    return json.dumps(payload) + '\n'


def findings(payload):
    """(dependency, advisory id) for every vulnerability in an audit."""
    return [(entry['name'], vuln.get('id', 'unnamed advisory'))
            for entry in payload['dependencies'] for vuln in entry['vulns']]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true',
                        help='compare the committed record with a fresh audit and write nothing')
    args = parser.parse_args(argv)

    expected = pins()
    payload, status, detail = run_audit()
    payload = record(payload, expected)
    text = render(payload)
    found = findings(payload)

    try:
        committed = RECORD.read_text(encoding='utf-8')
    except OSError as error:
        if args.check:
            print('FAILED: could not read %s: %s' % (RECORD.relative_to(ROOT), error))
            return 1
        committed = None

    failed = False
    # Report the advisories before any stale-record detail: this is the failure that must not be
    # buried in a comparison message, and a stale record is expected beside a new advisory.
    if found:
        print('%d known vulnerabilities in the pinned runtime set:' % len(found))
        for name, advisory in found:
            print('  %s: %s' % (name, advisory))
        print('Raise the pin to a fixed release, regenerate the record, and ship it.')
        failed = True

    if args.check and committed != text:
        print('%s does not match a fresh pip-audit of requirements.txt.'
              % RECORD.relative_to(ROOT))
        try:
            old = json.loads(committed or '{}')
            changed = [entry.get('name') for entry in old.get('dependencies', [])
                       if entry not in payload['dependencies']]
            if changed:
                print('  stale or reordered entries: ' + ', '.join(sorted(set(changed))))
        except (ValueError, AttributeError):
            print('  the committed file is not readable pip-audit JSON')
        print('Regenerate it with: python .github/scripts/dependency_audit.py')
        failed = True
    elif args.check:
        print('The record matches the audit of %d pins.' % len(expected))
    elif committed != text:
        RECORD.write_text(text, encoding='utf-8', newline='\n')
        print('Wrote %s from a pip-audit of %d pins.'
              % (RECORD.relative_to(ROOT), len(expected)))
    else:
        print('%s already matches the audit of %d pins.'
              % (RECORD.relative_to(ROOT), len(expected)))

    if failed:
        return 1
    if args.check:
        print('No known vulnerabilities in the %d pinned packages.' % len(expected))
    elif detail and 'No known vulnerabilities found' not in detail:
        print('pip-audit: ' + detail.splitlines()[-1])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
