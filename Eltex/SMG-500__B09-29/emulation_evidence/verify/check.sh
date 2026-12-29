#!/bin/bash
# Record only the VM PIDs and program names for other jobs on this shared host.
source "$HOME/lab_runs/B09-29/out/verify/env.sh"
{
    date -Is
    echo 'pgrep -a qemu-system (unrelated command lines omitted)'
    (pgrep -a qemu-system || :) | awk 'index($0,"B09-29"){print; next} {print $1,$2,"other job"}'
} > "$O/qemu-$1.txt"
if grep -Fq 'B09-29' "$O/qemu-$1.txt"; then
    echo "Another matching QEMU instance exists" >&2
    exit 1
fi
echo 'No VM for this sample.' >> "$O/qemu-$1.txt"
