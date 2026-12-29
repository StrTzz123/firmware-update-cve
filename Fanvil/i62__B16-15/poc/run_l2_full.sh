#!/bin/bash
# Level 2 (full chain): run the firmware's complete update entry point ota_file_upgrade_from_fp() under qemu-arm on
# PoC images, with a file-backed stand-in for the NAND partitions (see mkfake.py / ota_full.c), and check what was written.
# usage: bash run_l2_full.sh <unpacked rootfs dir> <ota_full binary (build_ota_full.sh)> <dir with *.z> <scratch dir> <out dir> [image names...]
set -u
R="$1"; BIN="$2"; IMG="$3"; WORK="$4"; OUT="$5"; shift 5
NAMES=("$@"); [ ${#NAMES[@]} -gt 0 ] || NAMES=(t1_vendor t4_poc_rootfs_only t3_tampered_restamped)
HERE="$(cd "$(dirname "$0")" && pwd)"
FAKE="$WORK/fake"
mkdir -p "$OUT"
{
echo "# host: $(uname -srm); $(qemu-arm --version | head -1)"
echo "# sha256($R/lib/libota.so) = $(sha256sum "$R/lib/libota.so" | cut -d' ' -f1)"
python3 -I "$HERE/mkfake.py" make "$FAKE"
for n in "${NAMES[@]}"; do
  rm -rf "$FAKE"; python3 -I "$HERE/mkfake.py" make "$FAKE" >/dev/null
  ARGS=()
  for i in $(seq 0 "$(( $(python3 -I "$HERE/mkfake.py" count) - 1 ))"); do ARGS+=(--bind "$FAKE/mtd$i" "/dev/mtd$i"); done
  echo
  echo "\$ bwrap --bind / / --dev /dev --bind \$FAKE/mtd* /dev/mtd* -- qemu-arm -L $R $BIN $IMG/$n.z"
  bwrap --bind / / --dev /dev "${ARGS[@]}" --die-with-parent -- qemu-arm -L "$R" "$BIN" "$IMG/$n.z" 2>&1
  echo "exit status: $?"
  echo "\$ mkfake.py verify \$FAKE $IMG/$n.z"
  python3 -I "$HERE/mkfake.py" verify "$FAKE" "$IMG/$n.z"
done
} | tee "$OUT/transcript_full.txt"
