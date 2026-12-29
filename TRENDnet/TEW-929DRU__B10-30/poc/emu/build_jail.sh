#!/bin/bash
# build_jail.sh <jail-dir> <extracted-rootfs> <board-id> <emu-dir>
# Copies the extracted rootfs to <jail-dir>, compiles the static trampoline and turns the copy into a
# qemu-aarch64 trampoline jail (see jail_front.py).  <jail-dir>/images/ is the mount point for the test images.
set -euo pipefail
J=$1; RFS=$2; BID=$3; E=$4
gcc -static -O2 -o "$J.xh" "$E/xh.c"
rm -rf "$J"; mkdir -p "$J"; cp -a "$RFS/." "$J/"
python3 -I "$E/jail_front.py" "$J" "$BID" "$J.xh" "$(command -v qemu-aarch64)"
rm -f "$J.xh"
mkdir -p "$J/proc/sys/vm" "$J/sys" "$J/dev/shm" "$J/tmp" "$J/run" "$J/images" "$J/var/run"
: > "$J/proc/sys/vm/drop_caches"          # stand-in so that "echo 3 > /proc/sys/vm/drop_caches" succeeds
cp "$E/poc_case.sh" "$J/poc_case.sh"
