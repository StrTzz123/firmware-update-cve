#!/usr/bin/env bash
. "$HOME/lab_runs/B16-11/out/env.sh"
prefix="$1-"
if [ "$1" = virt ]; then prefix=; fi
if pgrep -a qemu-system | grep -F "$B/"; then echo "Another B16-11 instance is running"; exit 1; fi
"$PY" "$O/mkinitrd.py" "$1"
"$PY" "$O/runvm.py" "$1" >"$O/${prefix}run.log" 2>&1
cat "$O/${prefix}run.log"
