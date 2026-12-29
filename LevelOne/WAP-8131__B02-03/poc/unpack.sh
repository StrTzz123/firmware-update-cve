#!/usr/bin/env bash
# B02-03 (LevelOne WAP-8131) -- unpack the vendor ZIP read-only into <workdir>/x (scratch).
#   x/zip/*.ubin                      outer U-Boot FIT image
#   x/ubi/firmware.ubi                the "ubi" FIT section (kernel + wifi_fw + ubi_rootfs volumes)
#   x/vols/firmware.ubi/img-*_vol-*   the UBI volumes (kernel FIT, SquashFS images)
#   x/rootfs                          unsquashed ubi_rootfs (aarch64 / musl, OpenWrt Chaos Calmer)
# usage: unpack.sh <workdir> <vendor.zip>
set -eu
W=$1; FW=$2
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W/x/zip" "$W/x/ubi"
sha256sum "$FW"
7z x -o"$W/x/zip" "$FW" > "$W/x/unzip.log" 2>&1; tail -2 "$W/x/unzip.log"
IMG=$(printf '%s' "$W"/x/zip/*.ubin)
# the FIT's "ubi" section starts at 0x3096f4 and is 226 erase blocks of 128 KiB
dd if="$IMG" of="$W/x/ubi/firmware.ubi" bs=131072 iflag=skip_bytes skip=3184372 count=226 status=none
ubireader_extract_images -o "$W/x/vols" "$W/x/ubi/firmware.ubi" > "$W/x/ubi_extract.log" 2>&1
V=$(printf '%s' "$W"/x/vols/firmware.ubi)
unsquashfs -processors 4 -no-progress -d "$W/x/rootfs" "$V"/*_vol-ubi_rootfs.ubifs > "$W/x/unsquash.log" 2>&1 || true
grep -q "created 2251 files" "$W/x/unsquash.log" || { echo "unexpected rootfs extraction:"; tail -5 "$W/x/unsquash.log"; exit 1; }
echo "FIT sections:"; python3 -I "$HERE/fit.py" info "$IMG" | sed -n '1,3p;$p'
echo "rootfs: $(find "$W/x/rootfs" -type f | wc -l) regular files under $W/x/rootfs"
