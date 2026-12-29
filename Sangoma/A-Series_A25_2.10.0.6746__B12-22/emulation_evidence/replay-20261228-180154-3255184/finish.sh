#!/usr/bin/env bash
set -eu
[ "$B" = "$HOME/lab_runs/B12-22" ]
[ "$W" = "$B/_work" ]
cd "$B"
pgrep -a qemu-system > "$O/qemu.after.txt" || test "$?" -eq 1
if grep -F -- "$W/" "$O/qemu.after.txt"; then
    echo 'A VM still references this run, keeping its files for inspection' >&2
    exit 1
fi
if [ -f "$O/vm-runs.tsv" ]; then
    awk 'NR==FNR {pid[$4]=1; next} $1 in pid {print}' "$O/vm-runs.tsv" "$O/qemu.after.txt" >"$O/qemu.pid-matches.txt"
fi
sha256sum --check "$O/sample.sha256" > "$O/hash-check.txt"
test ! -L "$W"
rm -rf -- "$W"
test ! -e "$W"
{
 date -Is
 cat "$O/hash-check.txt"
 echo '_work absent'
 echo 'pgrep -a qemu-system (complete output in qemu.after.txt)'
 echo 'No QEMU command line refers to this run directory.'
} > "$O/cleanup.txt"
