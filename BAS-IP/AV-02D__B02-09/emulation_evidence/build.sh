#!/bin/bash
set -euo pipefail
K="$HOME/datasets/kernels/arm_virt"
G="$PWD/_work/guest"
if [[ ! -d "$G/dnake" ]]; then
    mkdir -p "$G"/{dev,sys,proc,sbin,bin,etc,lib,system,mods,tmp,data/misc/wifi,usr/bin,usr/sbin,root,run,mnt,storage,cache}
    cp -a _work/rootfs "$G/dnake"
    rm -rf -- "$G/dnake/bin/.ssh"
    rm -f -- "$G/dnake/bin/dropbear" "$G/dnake/bin/scp"
    cp -a _work/system/. "$G/system/"
    ln -s mksh "$G/system/bin/sh"
    ln -s /bin/busybox "$G/system/bin/busybox"
    cp _work/bb/bin/busybox "$G/bin/busybox"
    chmod 755 "$G/bin/busybox"
    ln -s busybox "$G/bin/sh"
    printf 'root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/:/bin/false\n' >"$G/etc/passwd"
    printf 'root:x:0:\nnogroup:x:65534:\n' >"$G/etc/group"
    printf '127.0.0.1 localhost\n192.168.1.90 localhost-guest\n' >"$G/etc/hosts"
    mkdir -p "$G/system/etc"
    cp "$G/etc/hosts" "$G/system/etc/"
    printf '#!/bin/sh\nexec /bin/busybox mount -t ext4 "$@"\n' >"$G/bin/mount.ext4"
    chmod 755 "$G/bin/mount.ext4"
    cp "$K"/modules/{virtio_mmio,virtio-rng,virtio_blk,virtio_net,failover,net_failover}.ko _work/extra/*.ko "$G/mods/"
fi
cp out/init.sh "$G/init"
chmod 755 "$G/init"
( cd "$G" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet ) | gzip -1n >_work/boot.cpio.gz
sha256sum "$K/vmlinuz-6.1.0-50-armmp" _work/boot.cpio.gz "$G"/mods/*.ko
ls -lh _work/boot.cpio.gz
