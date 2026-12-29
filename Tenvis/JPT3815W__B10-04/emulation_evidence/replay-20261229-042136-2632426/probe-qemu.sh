#!/bin/bash
set -eu
O="$HOME/lab_runs/B10-04/out/replay-20261229-042136-2632426"
# Use the original harness socket with an extra serial log and restrict SLIRP.
args=()
while (( $# )); do
  case "$1" in
    -nic) args+=(-nic "${2/user,/user,restrict=on,ipv6=off,}"); shift 2 ;;
    -serial) args+=(-chardev "socket,id=b10con,path=${2#unix:},logfile=$O/probe-console.log" -serial chardev:b10con); shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
printf '%s\n' "$$" >"$O/probe.pid"
printf '%q ' /usr/bin/qemu-system-mipsel "${args[@]}" >"$O/probe.argv"
exec /usr/bin/qemu-system-mipsel "${args[@]}"
