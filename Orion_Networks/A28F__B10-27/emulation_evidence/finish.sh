#!/bin/bash
set -eu
. "$HOME/lab_runs/B10-27/out/env.sh"
test "$W" = "$HOME/lab_runs/B10-27/_work"
# PID/program only for unrelated jobs. Preserve complete lines for this sample, if any.
check_vm() {
    local stage="$1"
    pgrep -a qemu-system | awk '/-name B10-27-/ {print; next} {print $1,$2}' > "$OUT/qemu-$stage.txt"
    if grep -Fq -- '-name B10-27-' "$OUT/qemu-$stage.txt"; then
        echo 'A B10-27 VM is still running' >&2
        exit 1
    fi
}
check_vm preclean
sha256sum -c "$OUT/sample.sha256" > "$OUT/cleanup.txt"
rm -rf -- "$W"
test ! -e "$W"
check_vm after
{
    date -Is
    echo 'No B10-27 QEMU process in pgrep -a qemu-system.'
    echo 'Removed _work/.'
    sha256sum sample.fw
} >> "$OUT/cleanup.txt"
cat "$OUT/cleanup.txt"
