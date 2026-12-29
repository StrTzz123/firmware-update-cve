#!/bin/bash
set -euo pipefail
cd "$LAB/_work"
k=6.1.0-50-armmp
file=pool/main/l/linux/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb
hash=ddd1d8dd0c6beabb9eb96bcfab26549eb30c63331bae31de481ffae4af0e982a
for url in https://mirrors.tuna.tsinghua.edu.cn/debian https://deb.debian.org/debian; do
    echo "$url/$file"
    if curl -q -fsSL --connect-timeout 10 --max-time 320 "$url/$file" -o deb/kernel.deb &&
       echo "$hash  deb/kernel.deb" | sha256sum -c -; then break; fi
done
echo "$hash  deb/kernel.deb" | sha256sum -c -
mkdir -p kernel
dpkg-deb --fsys-tarfile deb/kernel.deb | tar -x -C kernel "./lib/modules/$k/kernel/drivers/watchdog/softdog.ko" "./boot/vmlinuz-$k"
cmp "kernel/boot/vmlinuz-$k" "$HOME/datasets/kernels/arm_virt/vmlinuz-$k"
cp "kernel/lib/modules/$k/kernel/drivers/watchdog/softdog.ko" guest/kmods/
sha256sum "kernel/boot/vmlinuz-$k" guest/kmods/softdog.ko
