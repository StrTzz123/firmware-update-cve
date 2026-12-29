#!/bin/bash
# B05-21 (Perle IOLAN Rack v5.0.G4): unpack the vendor update image (U-Boot FIT) with stdlib Python
# + squashfs-tools from the conda env.  Read-only for the firmware file.
#
# usage: unpack.sh <vendor fit.itb> <workdir>
#   -> <workdir>/fit_list.txt     every FIT node/property, MD5 cross-check, property-name list
#   -> <workdir>/parts/           kernel@1 (gzip kernel), fdt@1, ramdisk@1 (SquashFS xz)
#   -> <workdir>/rootfs/          extracted vendor rootfs (device nodes are skipped: not root)
set -euo pipefail
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
fit=$1; wd=$2
here=$(cd "$(dirname "$0")" && pwd)
[ -e "$wd/rootfs" ] && { echo "$wd/rootfs already exists, remove it first"; exit 1; }
mkdir -p "$wd"
python3 -I "$here/fit_tool.py" list "$fit" > "$wd/fit_list.txt"
python3 -I "$here/fit_tool.py" extract "$fit" "$wd/parts"
rc=0
unsquashfs -processors 4 -no-progress -no-xattrs -d "$wd/rootfs" "$wd/parts/ramdisk@1" > "$wd/unsquashfs.log" 2>&1 || rc=$?
[ "$rc" = 2 ] || { echo "unsquashfs failed ($rc)"; exit 1; }    # 2 = character/block devices not created
tail -n 3 "$wd/unsquashfs.log"
sed -n '/--- hash/,$p' "$wd/fit_list.txt"
