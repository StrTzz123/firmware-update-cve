#!/usr/bin/env bash
# B07-23 PoC step 3: build the lab initramfs (vendor 'NVT initramfs' cpio + vendor RW-overlay /usr
# + lab files) around the forged update package.  usage: build_initramfs.sh <_work dir>
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W="$1"
cd "$W"
K=poc/pkg/update/ISP/Kernel
rm -rf ovl lab ovl.cpio lab_fragment.cpio && mkdir -p ovl/usr lab/app/aver
# /usr/bin and /usr/lib live on the RW ext4 partition (bind-mounted over /usr by S06_FS_Overlay);
# S07_APP_Overlay mounts appfs at /mnt/app  (rdump <dir> <dest> creates <dest>/<dir basename>)
debugfs -R "rdump /usr/bin ovl/usr" rootfs.raw >/dev/null 2>&1
debugfs -R "rdump /usr/lib ovl/usr" rootfs.raw >/dev/null 2>&1
debugfs -R "dump /aver/go.sh lab/app/aver/go.sh" appfs.raw >/dev/null 2>&1          # /mnt/app -> /lab/app (symlink)
echo "overlay: $(find ovl -type f | wc -l) files, $(du -sh ovl | cut -f1); vendor /mnt/app/aver/go.sh: $(wc -l < lab/app/aver/go.sh) lines"
echo "overlay check: $(ls -l ovl/usr/bin/7za ovl/usr/lib/libcrypto.so.1.1 ovl/usr/lib/libssl.so.1.1 | awk '{printf "%s(%s) ", $9, $5}')"
cp tools/guest_init.sh lab/init && chmod 755 lab/init
cp poc/isp_forged.tar lab/isp_forged.tar
{
  echo "vendor_appfs_full_md5=$(cat fw/pkg/update/ISP/Kernel/appfs.full.md5)"
  echo "forged_appfs_full_md5=$(cat $K/appfs.full.md5)"
  echo "forged_appfs_md5=$(cat $K/appfs.md5)"
  echo "vendor_fdt_md5=$(cat fw/pkg/update/ISP/Kernel/fdt.md5)"
  echo "vendor_kernel_md5=$(cat fw/pkg/update/ISP/Kernel/kernel.md5)"
  echo "vendor_ramdisk_md5=$(cat fw/pkg/update/ISP/Kernel/ramdisk.md5)"
  echo "vendor_rootfs_full_md5=$(cat fw/pkg/update/ISP/Kernel/rootfs.full.md5)"
} > lab/reference.txt
cat lab/reference.txt
( cd ovl && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --quiet ) > ovl.cpio
( find lab -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --quiet ) > lab_fragment.cpio
cat ramdisk.cpio ovl.cpio lab_fragment.cpio | gzip -1 > lab.cpio.gz
ls -l lab.cpio.gz | awk '{print "lab.cpio.gz bytes:", $5}'
echo "overlay key files in cpio: $(cpio -it --quiet < ovl.cpio 2>/dev/null | command grep -c -E '^./(usr/bin/7za|usr/lib/libcrypto.so.1.1)$') ; lab fragment: $(cpio -it --quiet < lab_fragment.cpio 2>/dev/null | tr '\n' ' ')"
