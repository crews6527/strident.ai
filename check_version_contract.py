"""Check that every place that names the Strident.AI version agrees.

    python check_version_contract.py

Exits 0 when __version__, the newest CHANGELOG heading, the README heading and the
START-HERE banner all name the same three-part version, and 1 otherwise. Run it in CI
and before tagging a release.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_RE = re.compile(r'\d+\.\d+\.\d+')


def installed_version():
    text = (ROOT / 'pcs_agent' / '__init__.py').read_text(encoding='utf-8')
    match = re.search(r"^__version__\s*=\s*['\"](\d+\.\d+\.\d+)['\"]", text, re.MULTILINE)
    if not match:
        raise ValueError('pcs_agent/__init__.py has no __version__ assignment')
    return match.group(1)


def newest_changelog_version():
    text = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    match = re.search(r'^## \[(\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}$', text, re.MULTILINE)
    if not match:
        raise ValueError('CHANGELOG.md has no version heading')
    return match.group(1)


def readme_version():
    first = next((line.strip() for line in (ROOT / 'README.md').read_text(encoding='utf-8').splitlines() if line.strip()), '')
    if not first.startswith('# '):
        raise ValueError('README.md must open with a heading: ' + first)
    match = re.search(r'\((\d+\.\d+\.\d+)\)', first)
    if not match:
        raise ValueError('README.md heading must name the version: ' + first)
    return match.group(1)


def start_here_version():
    first = next((line.strip() for line in (ROOT / 'START-HERE.txt').read_text(encoding='utf-8').splitlines() if line.strip()), '')
    if 'STRIDENT.AI' not in first:
        raise ValueError('START-HERE.txt must open with the version banner: ' + first)
    match = re.search(r'\b(\d+\.\d+\.\d+)\b', first)
    if not match:
        raise ValueError('START-HERE.txt banner must name the version: ' + first)
    return match.group(1)


def main():
    checks = [
        ('pcs_agent/__init__.py __version__', installed_version),
        ('CHANGELOG.md newest heading', newest_changelog_version),
        ('README.md heading', readme_version),
        ('START-HERE.txt banner', start_here_version),
    ]
    values = {}
    problems = []
    for label, getter in checks:
        try:
            values[label] = getter()
        except (OSError, ValueError) as exc:
            problems.append(label + ': ' + str(exc))
    if not problems:
        expected = values[checks[0][0]]
        for label, _ in checks:
            if values[label] != expected:
                problems.append(label + ' says ' + values[label] + ', expected ' + expected)
    if problems:
        print('Version contract failed:')
        for problem in problems:
            print('  ' + problem)
        return 1
    print('Version contract OK: ' + values[checks[0][0]])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())