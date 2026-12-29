#!/bin/bash
# B04-25 lab launcher.
#   lab.sh <work_dir> <rev_dir> <out_dir> [seconds]
# <rev_dir> is the unpacked Rev E image (ramdisk.cpio + rootfs/, see poc/unpack_mwf.py).
# Everything runs inside a private user+net namespace with loopback only: the emulated device
# cannot reach the real Internet (nor the real upgrade.magewell.net).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
W=$1; E=$2; O=$3; SECS=${4:-600}
mkdir -p "$W/ctl" "$W/www" "$O"
[ -s "$W/run.cpio" ] || bash "$HERE/build_initramfs.sh" "$E" "$W"
PY=${PYTHON:-python3}
exec unshare -Urn bash -c 'ip link set lo up; exec "$0" -I "$1" --work "$2" --initrd "$3" --out "$4" --seconds "$5"' \
  "$PY" "$HERE/lab.py" "$W" "$W/run.cpio" "$O" "$SECS"
