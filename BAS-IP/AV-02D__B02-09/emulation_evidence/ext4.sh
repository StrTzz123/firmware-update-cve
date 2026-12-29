#!/bin/bash
set -euo pipefail
cd _work
url=https://deb.debian.org/debian/pool/main/l/linux/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb
echo "$url"
curl -q -fsSL --retry 1 --max-time 180 "$url" -o armmp.deb
sha256sum armmp.deb
mkdir -p extra
dpkg-deb --fsys-tarfile armmp.deb | tar -x -C extra --wildcards --no-same-owner --no-same-permissions --strip-components=1 --transform='s#^\./.*/#./#' '*/ext4.ko' '*/jbd2.ko' '*/mbcache.ko' '*/crc16.ko' '*/crc32c_generic.ko' '*/binder_linux.ko' '*/vmlinuz-6.1.0-50-armmp'
cmp extra/vmlinuz-6.1.0-50-armmp "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
for f in extra/*.ko; do echo "$f"; strings "$f" | grep '^depends='; done
