#!/bin/bash
set -eu
cp _work/rootfs/etc/inittab out/inittab.original
cp _work/rootfs/etc/mini_httpd.conf out/mini_httpd.conf
qemu-system-arm -machine help >out/machines.txt
{
date -u; uname -srmo; qemu-system-arm --version; ls -l ~/datasets/kernels/arm_virt
sha256sum ~/datasets/kernels/arm_virt/{vmlinuz-*,modules/{virtio_mmio,virtio_net,net_failover,failover}.ko}
} >out/environment.txt
python - <<'PY'
import gzip,re
from pathlib import Path
data=Path('_work/Image').read_bytes()
i=data.index(b'IKCFG_ST')
c=gzip.decompress(data[i+8:data.index(b'IKCFG_ED',i)]).decode()
with open('out/firmware-kernel-config.txt','w') as f:
 for l in c.splitlines():
  if re.search(r'CONFIG_(ARCH_VIRT|ARCH_OMAP|ARM_VIRT|ARCH_MULTI_V7|MULTI_IRQ|AUTO_ZRELADDR|VIRTIO|SERIAL_AMBA_PL011|BLK_DEV_INITRD|DEVTMPFS|CMDLINE|SQUASHFS|RD_GZIP)',l):
   print(l,file=f)
PY
{
cd _work/rootfs
echo '=== HTTP daemon selected by harness, and WebManager CGI ==='
ls -l usr/sbin/httpd
for x in bin/busybox.nosuid usr/www/root/manage.cgi; do file "$x"; readelf -h "$x"; done
echo '=== Mounts requested by firmware ==='
cat etc/fstab
echo '=== Original Web index checksum ==='
sha256sum usr/www/root/index.html
} >>out/layout.txt
