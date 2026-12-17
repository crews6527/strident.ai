"""Verify that protected release tags have not been moved.

    python check_protected_tags.py

Reads protected-tags.txt (one tag per line, '#' comments). For each tag that exists in
this repository it resolves the commit it points at and, when protected-tags.lock records
an expected commit, fails if they differ. Missing tags are reported but do not fail by
default; pass --strict to require every listed tag to be present.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, text=True)


def read_tags():
    tags = []
    for line in (ROOT / 'protected-tags.txt').read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        tags.append(line)
    return tags


def read_lock():
    lock = {}
    path = ROOT / 'protected-tags.lock'
    if not path.is_file():
        return lock
    for line in path.read_text(encoding='utf-8').splitlines():
        parts = line.split()
        if len(parts) == 2:
            lock[parts[0]] = parts[1]
    return lock


def resolve(tag):
    result = git('rev-parse', tag + '^{commit}')
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--strict', action='store_true', help='require every listed tag to exist')
    args = parser.parse_args()

    tags = read_tags()
    lock = read_lock()
    problems = []
    for tag in tags:
        commit = resolve(tag)
        if commit is None:
            message = 'protected tag is not present in this repository: ' + tag
            if args.strict:
                problems.append(message)
            else:
                print('WARN: ' + message)
            continue
        print(tag + ' -> ' + commit)
        if tag in lock and lock[tag] != commit:
            problems.append(tag + ' moved: expected ' + lock[tag] + ', found ' + commit)
    if problems:
        print('Protected-tag check failed:')
        for problem in problems:
            print('  ' + problem)
        return 1
    print('Protected tags OK.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())