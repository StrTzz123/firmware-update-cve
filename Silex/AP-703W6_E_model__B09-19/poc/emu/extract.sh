#!/usr/bin/env bash
# Unpack Silex AP-703W6 E model 2.2.0 (zip -> .VUP -> UBI -> SquashFS) into a scratch dir.
# usage: bash extract.sh <ap703w6_em_2_2_0.zip> <workdir>
# <workdir> then holds: zip/, part-*.bin, ubi/, rootfs/ (for static analysis, umask 077)
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
fw=$1; W=$2
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W"; cd "$W"
[ -f sample.zip ] || cp "$fw" sample.zip
sha256sum sample.zip
py=$HOME/.conda/envs/iotverify/bin/python
$py -I - <<'PY'
import zipfile
z = zipfile.ZipFile('sample.zip')
for i in z.infolist():
    print(f'{i.file_size:12d}  {i.filename}')
z.extractall('zip')
PY
vup=$(echo zip/*/AP-703W6_Em.bin)
sha256sum "$vup"
$py -I "$here/unpack_vup.py" "$vup" . | tee records.log
for f in part-00800000.bin part-03c00000.bin; do
  ubireader_display_info "$f" 2>&1 | grep -E 'Volume Name|Volumes| leb|size' | head -20
  ubireader_extract_images -o ubi "$f" >/dev/null 2>&1 || true
done
find ubi -type f -printf '%s %p\n'
# rootfs: static-analysis copy (dev/console cannot be created unprivileged; exit 2 is expected)
rc=0
unsquashfs -processors 3 -no-progress -d rootfs ubi/*/*-ubi_rootfs.ubifs >unsquash-rootfs.log 2>&1 || rc=$?
echo "rootfs unsquashfs exit=$rc (2 = only /dev/console could not be created)"
cat rootfs/etc/openwrt_release
ls -l rootfs/usr/sbin/sxcgi rootfs/usr/sbin/sxfirmparse rootfs/usr/lib/libsxsys.so* rootfs/usr/sbin/lighttpd
