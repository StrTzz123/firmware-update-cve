#!/bin/bash
# Build the B02-08 PoC boot media inside the work directory (nothing outside it is written).
#  - card.img : emulated eMMC (same layout as the Codex record): p2/p3 = unmodified v2.94
#               rootfs image (A/B), p5 = /data built from the image's own data skeleton
#               plus a lab observer (/data/rcS.local, /data/poc-observe)
#  - usb.img  : the "attacker" USB stick: one filesystem holding venus-data.tar.gz
#  - h3-poc.dtb : Orange Pi PC device tree + EHCI0
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
# usage: build_poc.sh <work dir> <script dir>   (work dir = the directory filled by extract.sh)
W=$(cd "$1" && pwd)
S=$(cd "$2" && pwd)
E=$W/extract
R=$E/rootfs
cd "$E"
echo "== payload"; ls -la venus.ext4 sw-description
echo "== data partition (vendor skeleton + observer)"
rm -f data.ext4
truncate -s 192M data.ext4
mkfs.ext4 -q -F -m 0 -L venus-data -E root_owner=0:0 -O ^orphan_file -d "$R/data" data.ext4
cat > "$W/data-debugfs.cmd" <<EOF
write $S/poc-rcS.local.sh /rcS.local
set_inode_field /rcS.local mode 0100755
write $S/poc-observe.sh /poc-observe
set_inode_field /poc-observe mode 0100755
ls -l /
EOF
debugfs -w -f "$W/data-debugfs.cmd" data.ext4 2>&1 | tail -12
e2fsck -nf data.ext4 | tail -2
echo "== sd card image"
python3 -I "$S/build_card.py" "$E"
echo "== device tree"
python3 -I "$S/h3-poc.py" "$W/h3-poc.dtb"
echo "== usb stick content"
python3 -I "$S/make_venus_data.py" "$W/poc/usbcontent"
tar tzvf "$W/poc/usbcontent/venus-data.tar.gz"
rm -rf "$W/poc/usbcontent/lost+found"
rm -f usb.img
truncate -s 64M usb.img
mkfs.ext4 -q -F -m 0 -L POC-STICK -d "$W/poc/usbcontent" usb.img
debugfs -R "ls -l /" usb.img 2>/dev/null
ls -la card.img usb.img "$W/h3-poc.dtb" data.ext4
sha256sum usb.img "$W/poc/usbcontent/venus-data.tar.gz" "$W/h3-poc.dtb"
echo BUILD_DONE
