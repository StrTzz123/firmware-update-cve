#!/usr/bin/env bash
set -euo pipefail
exec 9>_work/vm.lock
flock -n 9
rm -f _work/stop
bash out/mkinitrd.sh "${3:-}"
python out/run-vm.py "$1" "$2"
