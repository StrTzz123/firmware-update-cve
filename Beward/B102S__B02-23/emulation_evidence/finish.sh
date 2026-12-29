#!/usr/bin/env bash
# Run from the lab directory only after all local children have been waited for.
set -euo pipefail
cd "$HOME/lab_runs/B02-23"
B=$PWD
O=$(cd "$(dirname "$0")" && pwd)
umask 077
inspect_qemu() {
    echo '$ pgrep -a qemu-system  # count all, show B02-23 command lines only'
    local lines='' ec=0
    lines=$(pgrep -a qemu-system) || ec=$?
    if ((ec > 1)); then return "$ec"; fi
    printf '%s\n' "$lines" | awk -v b="$B/" 'NF {total++} index($0,b){print; matches++} END {print "total="total+0, "B02-23="matches+0; if (matches) exit 1}'
}
{
    date -Is
    echo 'Before cleanup'
    inspect_qemu
    echo '9d16e71bf42f5dcc29e6cf88e2b2d1d0eace773a50acc4ed66b762adaf0ac715  sample.fw' | sha256sum -c -
    sha256sum sample.fw
    if [[ -d "$B/_work" && ! -L "$B/_work" ]]; then rm -rf -- "$B/_work"; fi
    test ! -e "$B/_work" && test ! -L "$B/_work" || exit 1
    echo '_work absent'
    echo 'After cleanup'
    inspect_qemu
    date -Is
} >"$O/cleanup.log" 2>&1
