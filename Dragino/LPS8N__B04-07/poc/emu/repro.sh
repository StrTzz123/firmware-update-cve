#!/usr/bin/env bash
# End-to-end reproduction of the B04-07 emulation PoC (full-system QEMU, MIPS Malta).
#
#   bash poc/emu/repro.sh [FIRMWARE] [SCRATCH_DIR]
#   FIRMWARE     vendor sysupgrade image (read-only; default: the B04-07 download)
#   SCRATCH_DIR  extraction + initramfs + results (default: <report_dir>/_work/repro; delete it afterwards)
#
# Steps: unpack the SquashFS rootfs -> fetch the Debian 4.19.0-21-4kc-malta kernel package (modules
# only, sha256-checked) -> build the lab initramfs (unmodified vendor files + lab hooks) ->
# run_vm.py boots the vendor user space and performs the PoC against the live uhttpd.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
FW=${1:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_04/dragino/dragino-LBT--v5.4.1723705773-squashfs-sysupgrade.bin}
S=${2:-$HERE/../../_work/repro}
DEB=https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb
export PATH=$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH
PY=$HOME/.conda/envs/iotverify/bin/python

mkdir -p "$S/out"
cd "$S"
echo "[1/5] firmware"
sha256sum "$FW"
echo "[2/5] vendor rootfs (SquashFS at 0x160000)"
rm -rf rootfs
set +e
unsquashfs -no-progress -processors 2 -o 1441792 -d rootfs "$FW" > out/extract.log 2>&1
rc=$?
set -e
# exit 2 only means the unprivileged run could not create the character device dev/console
[[ $rc == 0 || $rc == 2 ]] || { echo "unsquashfs failed: rc=$rc"; exit 1; }
echo "      $(find rootfs -type f | wc -l) files"
echo "[3/5] Debian Malta kernel package (bridge / PCnet32 / phram modules)"
if [ ! -f malta.deb ]; then
    curl -q -fSs --max-time 150 --retry 2 "$DEB" -o malta.deb
fi
echo "2866a3f2bd33f43b3619cd10b60a9f730c3dd4384db65ab042feb1c8a521ecfb  malta.deb" | sha256sum -c -
rm -rf malta
dpkg-deb -x malta.deb malta
echo "[4/5] lab initramfs"
"$PY" "$HERE/build.py" --rootfs rootfs --modules malta --lab "$HERE/lab" --work .
echo "[5/5] full-system QEMU + PoC"
"$PY" "$HERE/run_vm.py" --work . --out out
echo "results: $S/out (console.log, poc.log, *.http, vm.json, flash.dump.bin)"
