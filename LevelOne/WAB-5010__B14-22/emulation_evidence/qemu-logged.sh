#!/bin/bash
set -eu
args=()
while (( $# )); do
  case "$1" in
    -nic) args+=(-nic "$2,restrict=on"); shift 2 ;;
    -serial)
      sock=${2#unix:}; sock=${sock%%,*}
      args+=(-chardev "socket,id=b14,path=$sock,server=on,wait=off,logfile=$B14_OUT/harness-console.log" -serial chardev:b14)
      shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
printf '%q ' /usr/bin/qemu-system-mips "${args[@]}" >"$B14_OUT/harness-qemu.txt"
printf '\n' >>"$B14_OUT/harness-qemu.txt"
exec /usr/bin/qemu-system-mips "${args[@]}"
