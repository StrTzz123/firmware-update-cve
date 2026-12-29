#!/bin/sh
# Level 2: run the firmware's own /lib/libota.so integrity routines on the PoC images (qemu-arm user mode).
# usage: sh run_l2.sh <unpacked rootfs dir> <ota_check binary (build_ota_check.sh)> <dir with t1_vendor.z t2_*.z t3_*.z> <out dir>
R="$1"; BIN="$2"; IMG="$3"; OUT="$4"
mkdir -p "$OUT"
{
echo "# host: $(uname -srm); $(qemu-arm --version | head -1)"
echo "# sha256($R/lib/libota.so) = $(sha256sum "$R/lib/libota.so" | cut -d' ' -f1)"
for n in t1_vendor t2_tampered_stale_crc t3_tampered_restamped; do
  echo
  echo "\$ bwrap --unshare-pid --dev-bind / / qemu-arm -L $R $BIN $IMG/$n.z"
  bwrap --unshare-pid --dev-bind / / qemu-arm -L "$R" "$BIN" "$IMG/$n.z" 2>&1
  echo "exit status: $?"
done
} | tee "$OUT/transcript.txt"
