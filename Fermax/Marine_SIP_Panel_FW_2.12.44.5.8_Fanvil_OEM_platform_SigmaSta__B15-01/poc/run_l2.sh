#!/bin/sh
# Level 2: run the firmware's own /lib/libota.so integrity routines on the three PoC images (qemu-arm user mode).
# usage: sh run_l2.sh <unpacked rootfs dir> <ota_check binary (build_ota_check.sh)> <dir with t2_orig.z t3_*.z t4_*.z> <out dir>
R="$1"; BIN="$2"; IMG="$3"; OUT="$4"
echo "# host: $(uname -srm); $(qemu-arm --version | head -1)"
echo "# sha256(libota.so) = $(sha256sum "$R/lib/libota.so" | cut -d' ' -f1)"
for n in t2_orig t3_tampered_stale_crc t4_tampered_restamped; do
  echo "\$ qemu-arm -L $R $BIN $IMG/$n.z"
  qemu-arm -L "$R" "$BIN" "$IMG/$n.z" > "$OUT/$n.out" 2>&1
  echo "exit status: $?"
  cat "$OUT/$n.out"; echo
done
