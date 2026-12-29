#!/usr/bin/env bash
# B02-03 -- prepare the kernel side of the full-system emulation in <workdir>/emu:
#   dl/linux, dl/initrd.gz   Debian bookworm arm64 netboot kernel + installer initrd (modules only)
#   lab/*.ko                 virtio / bridge modules matching that kernel
#   lab/nic.bin              in-memory stand-in for the NIC/MAC partition (mtdblock15)
# The vendor firmware is aarch64 (IPQ6018); the server harness only ships 32-bit kernels and
# QEMU has no IPQ6018 machine, so the vendor rootfs runs as an initramfs on the Debian kernel.
# usage: prep_kernel.sh <workdir>
set -eu
W=$1
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
NET=https://mirrors.tuna.tsinghua.edu.cn/debian/dists/bookworm/main/installer-arm64/current/images
mkdir -p "$W/emu/dl" "$W/emu/di" "$W/emu/lab"
cd "$W/emu/dl"
for f in SHA256SUMS netboot/debian-installer/arm64/linux netboot/debian-installer/arm64/initrd.gz; do
	[ -f "$(basename $f)" ] || curl -q -fsSL --connect-timeout 15 --retry 2 --max-time 240 "$NET/$f" -o "$(basename $f)"
done
grep -E ' netboot/debian-installer/arm64/(linux|initrd.gz)$| ./netboot/debian-installer/arm64/(linux|initrd.gz)$' SHA256SUMS | sed 's| .*/|  |' > debian.sha256
sha256sum -c debian.sha256
cp "$HERE/lab/debian.sha256" ./debian.sha256.recorded
sha256sum -c debian.sha256.recorded		# same kernel/initrd as in the recorded run
cd "$W/emu/di"
# mtd.ko = MTD core (gives /proc/mtd and /sys/class/mtd without any device); the rest is the NIC/bridge set
gzip -dc ../dl/initrd.gz | cpio -id --no-absolute-filenames --no-preserve-owner '*/mtd.ko' '*/virtio_mmio.ko' '*/virtio_net.ko' \
	'*/failover.ko' '*/net_failover.ko' '*/virtio-rng.ko' '*/llc.ko' '*/stp.ko' '*/bridge.ko' '*/8021q.ko' '*/garp.ko' '*/mrp.ko' 2>/dev/null
find . -type f -name '*.ko' -exec cp {} "$W/emu/lab/" \;
# locally administered MACs (52:54:00:02:03:01..04) padded to one 128 KiB erase block
python3 -I -c "
import sys
b=b''.join(bytes.fromhex('5254000203')+bytes([i]) for i in range(1,5))
open(sys.argv[1]+'/nic.bin','wb').write(b.ljust(131072,b'\xff'))" "$W/emu/lab"
LAB=$W/emu/lab
for m in mtd virtio_mmio virtio_net net_failover failover virtio-rng llc stp bridge garp mrp 8021q; do
	[ -f "$LAB/$m.ko" ] || { echo "HARNESS ERROR: kernel module $m.ko not found in the initrd"; exit 1; }
done
ls "$LAB/"
