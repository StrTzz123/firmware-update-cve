#!/usr/bin/env bash
# vm_quit.sh <run_dir> — shut down ONLY the VM whose pid file is inside <run_dir> and wait for it to exit.
set -euo pipefail
RUN="$1"
[ -f "$RUN/qemu.pid" ] || { echo "no qemu.pid in $RUN"; exit 0; }
PID="$(cat "$RUN/qemu.pid")"
if [ -d "/proc/$PID" ] && tr '\0' ' ' < "/proc/$PID/cmdline" | grep -q "qemu-system-aarch64.*$RUN/overlay.qcow2"; then
  echo "quit" | timeout 5 socat - "UNIX-CONNECT:$RUN/monitor.sock" >/dev/null 2>&1 || kill "$PID"
  for _ in $(seq 1 40); do [ -d "/proc/$PID" ] || break; sleep 0.5; done
  [ -d "/proc/$PID" ] && kill -9 "$PID" || true
  echo "stopped qemu pid $PID"
else
  echo "pid $PID is not this run's VM (already gone?)"
fi
