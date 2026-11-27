#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
if command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
    python3 localize.py "$@"
    result=$?
else
    echo "Python 3.9 以降を python.org からインストールしてください。"
    result=1
fi
if [[ -t 0 && $# == 0 ]]; then
    read -r -p "Enter キーで閉じる " _
fi
exit "$result"
