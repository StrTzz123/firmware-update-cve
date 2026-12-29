#!/bin/bash
# Build the lab inputs for B08-25 from the firmware ISO (read-only) and the vendor package:
#   bash make_lab_inputs.sh <firmware.iso> <lab_work_dir> <poc/emu dir>
#  - <lab_work_dir>/iso/                       7z x of the ISO
#  - <lab_work_dir>/lab-initrd.img             vendor images/initrd.img + appended newc cpio with the hook
#  - <lab_work_dir>/poc-dpi/panabitdb/         attacker "DPI package": vendor dpi.so, vendor dict.so + marker
set -euo pipefail
FW=$1; W=$2; EMA=$3
mkdir -p "$W" "$W/extra/etc/rc.d/rc3.d" "$W/poc-dpi/panabitdb"
cd "$W"
7z x -y -o"$W/iso" "$FW" > "$W/unpack.log" 2>&1 || { tail -5 "$W/unpack.log"; exit 1; }
# vendor package: pull root/panabit.tgz out of the initrd, take bin/dpi.so and bin/dict.so
mkdir -p "$W/initrd-x"
xz -dc "$W/iso/images/initrd.img" > "$W/initrd-x/initrd"
( cd "$W/initrd-x" && cpio -idm --no-preserve-owner --quiet 'root/panabit.tgz' < initrd 2>/dev/null )
mkdir -p "$W/initrd-x/pkg" && tar --no-same-owner -xzf "$W/initrd-x/root/panabit.tgz" -C "$W/initrd-x/pkg"
PKG=$(ls -d "$W"/initrd-x/pkg/*/ | head -1)
cp "$PKG/bin/dpi.so" "$W/poc-dpi/panabitdb/dpi.so"
{ cat "$PKG/bin/dict.so"; printf '\nB08-25 POC MARKER attacker-controlled dict.so (no signature check)\n'; } > "$W/poc-dpi/panabitdb/dict.so"
printf 'attacker-controlled file extracted from the unsigned DPI package (B08-25 PoC)\n' > "$W/poc-dpi/panabitdb/attacker_marker.txt"
# lab hook appended to the vendor install initrd (the vendor installer copies it to the disk)
install -m 755 "$EMA/S99zzpoc" "$W/extra/etc/rc.d/rc3.d/S99zzpoc"
( cd "$W/extra" && printf '%s\n' etc/rc.d/rc3.d/S99zzpoc | cpio --quiet -o -H newc --owner=0:0 ) > "$W/lab-hook.cpio"
cat "$W/iso/images/initrd.img" "$W/lab-hook.cpio" > "$W/lab-initrd.img"
sha256sum "$FW" "$W/iso/images/initrd.img" "$W/lab-initrd.img" "$PKG/bin/dpi.so" "$PKG/bin/dict.so" "$W/poc-dpi/panabitdb/"* > "$W/lab-inputs.sha256"
rm -rf -- "${W:?}/initrd-x"
cat "$W/lab-inputs.sha256"
