#!/usr/bin/env bash
# B08-24 - Solar-Log Base 6.4.3_178 - full-system emulation of the hard-coded root password fallback.
#
# Usage:   sh poc/run_emulation.sh <firmware.bin> <workdir> [--build-only]
#
# 1. unpacks the update package (gzip -> 4 XOR-0xd3 records) and extracts the two UBIFS images
# 2. builds two lab initramfs archives from them (vendor files byte-identical, modes from the UBIFS index):
#      boot_pristine.cpio    root + slcore, plus /lab/start (rdinit -> exec /sbin/init) and /lab/watch
#      boot_dropshadow.cpio  the same archive minus etc/shadow   (only difference, see cmp_initramfs.py)
# 3. boots each one with the vendor kernel + DTB on qemu-system-arm -M mcimx6ul-evk and tries an SSH
#    password login as root with the hard-coded default (vm_run.py: one VM at a time, always stopped).
#
# Needs: qemu-system-arm, ssh (OpenSSH >= 8.4, SSH_ASKPASS_REQUIRE), the conda env (ubireader).
set -eu
FW=$(realpath "$1")
W=$(realpath -m "$2")
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH="$HOME/.conda/envs/iotverify/bin:$PATH"
CPY=$HOME/.conda/envs/iotverify/bin/python
PASSWORD='irX[T[g:wQkkH4Hia7Q_F'
KVER=6.12.85-solar-log-gbf51287352e8

mkdir -p "$W"
cd "$W"
echo "== 1. unpack package -> $W/records"
python3 -I "$HERE/unpack.py" "$FW" "$W"
ubireader_extract_files -o "$W/root" "$W/records/root.ubifs"
ubireader_extract_files -o "$W/slcore" "$W/records/slcore.ubifs"

echo "== 2. build initramfs images"
for v in pristine dropshadow; do
  label="pristine vendor image (control)"
  extra=""
  if [ "$v" = dropshadow ]; then label="TRIGGER simulation: /etc/shadow missing"; extra="--drop-shadow"; fi
  "$CPY" "$HERE/emu/build_initramfs.py" --root-ubifs records/root.ubifs --root-tree root \
     --slcore-ubifs records/slcore.ubifs --slcore-tree slcore --out "boot_$v.cpio" \
     --label "$label" $extra
done
sha256sum boot_pristine.cpio boot_dropshadow.cpio
python3 -I "$HERE/emu/cmp_initramfs.py" boot_pristine.cpio boot_dropshadow.cpio
[ "${3:-}" = "--build-only" ] && exit 0

echo "== 3a. control boot: pristine image"
python3 -I "$HERE/emu/vm_run.py" --kernel "root/boot/zImage-$KVER" --dtb root/boot/imx6ul-sds-sl60.dtb \
  --initrd boot_pristine.cpio --out "$W/run_control" --password "$PASSWORD"

echo "== 3b. trigger boot: image without etc/shadow"
python3 -I "$HERE/emu/vm_run.py" --kernel "root/boot/zImage-$KVER" --dtb root/boot/imx6ul-sds-sl60.dtb \
  --initrd boot_dropshadow.cpio --out "$W/run_trigger" --password "$PASSWORD" \
  --command "id; echo ---; grep '^root:' /etc/shadow; echo ---; grep -n '^PermitRootLogin' /etc/ssh/sshd_config; uname -r"

echo "== done: see $W/run_control and $W/run_trigger (console.log, ssh_*.txt, run.json)"
