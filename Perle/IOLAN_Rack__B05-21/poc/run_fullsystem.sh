#!/bin/bash
# B05-21: Level-1 (full-system QEMU) verification.
#
# Boots the rootfs of the forged image and, as a control, the unmodified vendor rootfs on
# qemu-system-arm -M virt (Debian armmp kernel as substitute for the board-specific vendor
# kernel; vendor userland, vendor /sbin/init + inittab, vendor mini_httpd).
#
# usage: run_fullsystem.sh <workdir> <vendor fit.itb>
#   needs  <workdir>/rootfs            (unpack.sh)
#          <workdir>/harness/chkimg    (chkimg/build.sh)
#          <workdir>/forge/forged.itb, <workdir>/forge/ramdisk_forged.squashfs   (forge.sh)
#   writes <workdir>/vmout/{forged,vendor}/{console.log,run.log,http_*.txt,host-ss.txt}
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
wd=$1; fit=$2
here=$(cd "$(dirname "$0")" && pwd)
lab=$wd/lab
ko_dir=$HOME/datasets/kernels/arm_virt/modules
[ -e "$lab/rootfs_forged" ] && { echo "remove $lab/rootfs_forged first"; exit 1; }
mkdir -p "$lab"
for ko in virtio_mmio failover net_failover virtio_net; do cp "$ko_dir/$ko.ko" "$lab/"; done
cp "$here/emu/lab-init" "$here/emu/observe" "$lab/"
chmod 755 "$lab/lab-init" "$lab/observe"
cp "$wd/harness/chkimg" "$lab/chkimg"
cp "$fit" "$lab/vendor_firmware.bin"
cp "$wd/forge/forged.itb" "$lab/forged.itb"
rc=0
unsquashfs -processors 4 -no-progress -no-xattrs -d "$lab/rootfs_forged" "$wd/forge/ramdisk_forged.squashfs" \
        > "$lab/unsquash_forged.log" 2>&1 || rc=$?
[ "$rc" = 2 ] || { echo "unsquashfs failed ($rc)"; exit 1; }
ln -sfn "$(readlink -f "$wd/rootfs")" "$lab/rootfs_vendor"
python3 "$here/emu/run_vm.py" "$lab" "$wd/vmout" forged
python3 "$here/emu/run_vm.py" "$lab" "$wd/vmout" vendor
if pgrep -a qemu-system | grep -q B05-21; then echo 'B05-21 QEMU process still running!'; exit 1; fi
echo 'no B05-21 QEMU process left'
for d in forged vendor; do
    echo "=== vmout/$d: guest console (lab section) ==="
    tr -d '\r' < "$wd/vmout/$d/console.log" | awk '/=== LAB 1/{f=1} /=== LAB 4/{f=0} f'
    echo "--- host curl /b05_21_poc.txt: $(head -n 1 "$wd/vmout/$d/http_poc.txt")"
done
