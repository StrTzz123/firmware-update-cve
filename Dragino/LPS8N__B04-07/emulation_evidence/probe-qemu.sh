#!/usr/bin/env bash
# Keep the harness's Unix serial socket and loopback forwards, record serial output, isolate guest traffic.
set -eu
args=()
while (( $# )); do
  case "$1" in
    -nic) args+=(-nic "$2,restrict=on"); shift 2;;
    -serial)
      sock=${2#unix:}; sock=${sock%%,*}
      args+=(-chardev "socket,id=logserial,path=$sock,server=on,wait=off,logfile=$LAB/out/probe-console.log" -serial chardev:logserial)
      shift 2;;
    *) args+=("$1"); shift;;
  esac
done
printf '%q ' /usr/bin/qemu-system-mips "${args[@]}" >"$LAB/out/probe-qemu.argv"
printf '\n' >>"$LAB/out/probe-qemu.argv"
echo "$$" >"$LAB/out/probe.pid.txt"
exec /usr/bin/qemu-system-mips "${args[@]}"
