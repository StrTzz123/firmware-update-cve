#!/usr/bin/env bash
. "$HOME/lab_runs/B16-11/out/env.sh"
cd "$W"
tail -c +65 rootfs/boot/zImage.img > zImage
qemu-system-arm -machine help > "$O/machines.txt"
{
qemu-system-arm --version
file zImage
binwalk zImage
"$PY" - <<'PY'
from pathlib import Path
import lzma
s=Path('zImage').read_bytes()[10652:]
k=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(s)
Path('kernel.unpacked').write_bytes(k)
PY
strings kernel.unpacked | grep -iE 'Linux version|hi3520d'
K="$HOME/datasets/kernels/arm_virt"
file "$K/vmlinuz-6.1.0-50-armmp"
sha256sum zImage "$K/vmlinuz-6.1.0-50-armmp" "$K/modules/"{virtio_mmio,failover,net_failover,virtio_net}.ko
grep -E 'CONFIG_(CRAMFS|JFFS2_FS|MTD=|NET_FAILOVER|FAILOVER|VIRTIO(_NET|_MMIO)?=|SERIAL_AMBA_PL011|RD_GZIP|BLK_DEV_INITRD)' "$K"/config-6.1.0-50-armmp
} > "$O/kernel.txt" 2>&1
