#!/bin/bash
# Emulation run for CVE report B04-19 (Sumavision EMR3.0, unauthenticated TCP:22 update service).
#
# usage: run_emu.sh NAME MAXCONN -- CLIENT_CMD...
#
# Starts vxstub.elf (the vendor TaskUpdata code) under qemu-arm inside a private network
# namespace, so that TCP port 22 can be bound without privileges and no packet can leave the
# host, then runs CLIENT_CMD in the same namespace. The shim exits when the vendor code calls
# accept() for the (MAXCONN + 1)-th time or when it calls Reboot().
#
# Environment: VXWORKS = path of the vendor VxWorks_V3039/vxWorks ELF (default: unpacked
#              under <report_dir>/_work/emu/extracted), OUT = output directory (default
#              <report_dir>/_work/emu/out).
# Outputs in $OUT:
#   NAME_harness.log  shim log: every service call the vendor code makes
#   NAME_strace.log   qemu-arm -strace (host system calls)
#   NAME_inasm.log    qemu-arm -d in_asm: every vendor instruction block QEMU translated
#   NAME_flash.bin    emulated NOR flash content at Reboot()
#   NAME_client.log   stdout/stderr and exit code of CLIENT_CMD
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
R=$(cd "$HERE/../.." && pwd)
OUT=${OUT:-$R/_work/emu/out}
V=${VXWORKS:-$R/_work/emu/extracted/EMR3.0_V3.0.3.9/VxWorks_V3039/vxWorks}
IP=$(command -v ip)
NAME=${1:?name}; MAXCONN=${2:?max connections}; shift 2
[ "${1:-}" = "--" ] && shift
mkdir -p "$OUT" || exit 1
rm -f "${OUT:?}/${NAME:?}_flash.bin" "${OUT:?}/${NAME:?}_qemu.log" "${OUT:?}/${NAME:?}_strace.log" "${OUT:?}/${NAME:?}_inasm.log"
unshare -Urn bash -c '
  set -u
  Q=$1; V=$2; MAXCONN=$3; OUT=$4; NAME=$5; IP=$6; shift 6
  "$IP" link set lo up
  timeout 300 qemu-arm -strace -d in_asm -D "$OUT/${NAME}_qemu.log" "$Q" "$V" "$MAXCONN" "$OUT/${NAME}_flash.bin" > "$OUT/${NAME}_harness.log" 2>&1 &
  QPID=$!
  for i in $(seq 1 150); do
    grep -q "listen(" "$OUT/${NAME}_harness.log" 2>/dev/null && break
    kill -0 $QPID 2>/dev/null || break
    sleep 0.1
  done
  "$@" > "$OUT/${NAME}_client.log" 2>&1
  echo "client exit=$?" >> "$OUT/${NAME}_client.log"
  wait $QPID
  echo "qemu exit=$?" >> "$OUT/${NAME}_harness.log"
' _ "$HERE/vxstub.elf" "$V" "$MAXCONN" "$OUT" "$NAME" "$IP" "$@"
# -strace and -d in_asm share one QEMU log file: split the system-call lines from the translated blocks
awk -v out="$OUT" -v name="$NAME" '/^[0-9]+ [A-Za-z_0-9]+\(/ { print > (out "/" name "_strace.log"); next } { print > (out "/" name "_inasm.log") }' \
    "$OUT/${NAME}_qemu.log"
rm -f "${OUT:?}/${NAME:?}_qemu.log"
echo "[run_emu] $NAME: harness log $OUT/${NAME}_harness.log, client log $OUT/${NAME}_client.log"
