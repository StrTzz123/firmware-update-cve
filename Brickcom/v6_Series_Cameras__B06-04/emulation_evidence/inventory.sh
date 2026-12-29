#!/usr/bin/env bash
set -eu
cd "$RUN"
HOME="$TMPDIR" binwalk sample.fw > out/binwalk.txt 2>&1
python - <<'PY'
import zlib
from pathlib import Path
s=Path('sample.fw').read_bytes()
assert s[104:108]==bytes.fromhex("27051956") and s[5105344:5105348]==b'hsqs'
Path('_work/zImage').write_bytes(s[168:168+2721872])
k=zlib.decompress(s[18268:],31)
Path('_work/Image').write_bytes(k)
Path('_work/kernel.config').write_bytes(zlib.decompress(k[3843336:],31))
PY
python out/components.py > out/components.txt
HOME="$TMPDIR" binwalk _work/Image > out/kernel-scan.txt
if [ ! -d _work/squashfs ]; then
  unsquashfs -offset 5105344 -processors 2 -no-progress -d _work/squashfs sample.fw > out/unsquashfs.log 2>&1
fi
qemu-system-arm -machine help > out/arm-machines.txt
{
  date -Is
  sha256sum sample.fw
  cat out/components.txt
  file sample.fw _work/{uImage_kernel,zImage,Image,Brickcom.cab,Activex.cfg,rootfs.img}
  sha256sum _work/{uImage_kernel,Brickcom.cab,Activex.cfg,rootfs.img}
  head -c 52 sample.fw | strings
  cat out/binwalk.txt
  echo "=== vendor kernel ==="
  grep -E '^(# Linux/arm|CONFIG_(ARCH_GM|CPU_FA|CPU_32v|CMDLINE|BLK_DEV_INITRD|INITRAMFS|OABI|AEABI)|# CONFIG_BLK_DEV_INITRD)' _work/kernel.config
  echo "=== Web plugin archive (list only) ==="
  7z l _work/Brickcom.cab || :
  echo "=== SquashFS ==="
  unsquashfs -s -offset 5105344 sample.fw
  cd _work/squashfs
  file squashfs_init etc/init.d/rc.sysinit etc/init.d/vg_boot.sh
  for bin in camera_bin/bin/{busybox,bootinit,mini_httpd,netmngr,fwupgrade} lib/ld-uClibc-0.9.32.so; do
    echo "=== /$bin ==="
    file "$bin"
    readelf -h "$bin"
    readelf -A "$bin"
    readelf -l "$bin" | grep 'interpreter' || :
    readelf -d "$bin" | grep 'NEEDED' || :
  done
  echo "=== extracted tree, symlinks not followed ==="
  LC_ALL=C find . -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3
} >out/layout.txt 2>&1
