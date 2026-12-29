#!/bin/bash
# Full-system PoC run for B07-16 (EnGenius EWS377AP v3, ARM32/musl userland).
#
# The emulated device has to download from the fake firmware server, so slirp runs without
# `restrict=on`. To keep the vendor daemons inside the VM away from the real network, QEMU and the
# fake server run in a user+network namespace that has loopback only (no root needed).
#
# usage: bash run_poc.sh <out-dir> <work-dir> <squashfs> <genuine.bin> <forged.bin> <corrupted.bin> [timeout-s]
#   <work-dir>  must contain rootfs/ (extracted vendor rootfs, read-only use)
#   <squashfs>  extracted ubi_rootfs volume of the original firmware
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(readlink -f "$1"); work=$(readlink -f "$2"); image=$(readlink -f "$3")
genuine=$(readlink -f "$4"); forged=$(readlink -f "$5"); corrupted=$(readlink -f "$6"); timeout=${7:-1500}
mkdir -p "$out"
exec unshare -Urn sh -c '
  ip link set lo up || exit 90
  exec python3 -I "$0" --lab "$1" --work "$2" --rootfs "$2/rootfs" --image "$3" \
      --genuine "$4" --forged "$5" --corrupted "$6" --out "$7" --timeout "$8"' \
  "$here/run_vm_poc.py" "$here" "$work" "$image" "$genuine" "$forged" "$corrupted" "$out" "$timeout"
