#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
python3 verify_release_download.py "$@"
status=$?
echo
read -r -p 'Press Return to close. ' _ || true
exit "$status"
