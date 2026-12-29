#!/usr/bin/env bash
# B13-29 PoC preparation (run on the server, from the report directory):
#   bash poc/emu/prepare.sh "/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_13/netis/netis(MW5230_EU)-V2.2.39550.bin"
# Everything is written below <report_dir>/_work/ (delete it afterwards).
# Then:  python3 -I poc/emu/run_vm.py vendor   # update-chain PoC on the vendor firmware
#        python3 -I poc/emu/run_vm.py evil     # boot the crafted image (backdoor) + negative control
set -eu
umask 022
FW=$1
RD=$(cd "$(dirname "$0")/../.." && pwd)
W=$RD/_work
export PATH=$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH
PY=$HOME/.conda/envs/iotverify/bin/python
mkdir -p "$W/dl"
cd "$W"
sha256sum "$FW" | tee sample.sha256            # expect 645e08b9...74b2b
cp "$FW" vendor.bin

# 1) vendor rootfs: SquashFS 4.0 at file offset 0x15FC62 (rc=2: 41 device nodes cannot be created as non-root)
unsquashfs -no-progress -processors 2 -d rootfs -o 1440866 vendor.bin > unpack.log 2>&1 || echo "unsquashfs rc=$? (device nodes skipped)"

# 2) attacker-crafted image (no key, no secret): rootfs replaced, header length + 16-bit checksum re-balanced
$PY -I "$RD/poc/build_evil_image.py" --vendor vendor.bin --work "$W" --out "$W"

# 3) helper files for the guest: static BusyBox (PID 1 + utilities) and the Debian Malta kernel modules
#    (network + bridge + RAM-backed MTD "flash"); neither package is installed on the host
curl -q -fSs --retry 2 --max-time 120 https://archive.debian.org/debian/pool/main/b/busybox/busybox-static_1.30.1-4_mips.deb -o dl/busybox-static_1.30.1-4_mips.deb
echo "7dcb0c063198fe3e2651f3bf72a6cd9c3668317b913b65fbdc4702deac0c354f  dl/busybox-static_1.30.1-4_mips.deb" | sha256sum -c
dpkg-deb -x dl/busybox-static_1.30.1-4_mips.deb tools
curl -q -fSs --retry 2 --max-time 400 https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb -o dl/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb
echo "2866a3f2bd33f43b3619cd10b60a9f730c3dd4384db65ab042feb1c8a521ecfb  dl/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb" | sha256sum -c
dpkg-deb -x dl/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb linux
cmp linux/boot/vmlinux-4.19.0-21-4kc-malta ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta && echo "Debian kernel == datasets/kernels/mipseb kernel"
ls -la "$W"/vendor.bin "$W"/evil.bin "$W"/evil_badsum.bin "$W"/tools/bin/busybox
