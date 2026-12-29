#!/usr/bin/env bash
set -eu
base=$HOME/lab_runs/B04-08
qemus=$(pgrep -a qemu-system || :)
{
    date -u
    echo '$ pgrep -a qemu-system'
    echo "Lines shown for this run only. Total QEMU processes (all jobs): $(printf '%s\n' "$qemus" | grep -c '^[0-9]' || :)"
    if printf '%s\n' "$qemus" | grep -F "$base/"; then
        echo 'B04-08 VM still running'; exit 1
    else
        echo 'B04-08: no matching QEMU process'
    fi
}
