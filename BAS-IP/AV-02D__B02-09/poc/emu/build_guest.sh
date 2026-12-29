#!/bin/bash
# Stage the emulated guest for the BAS-IP AV-02D (B02-09) PoC and pack it into
# an initramfs. Everything is written under the scratch directory $W = $1
# (expects $W/rootfs = unpacked firmware, $W/bb, $W/extra, $W/system.img,
# and this script's directory for init.sh / extract_android.py).
#
# The firmware image is only the /dnake application partition (Android 4.4
# "KitKat" userland on an Allwinner SoC): no kernel, no /system. We therefore
# boot the Debian armmp kernel from ~/datasets/kernels, add the Bionic linker,
# mksh and libraries taken from Google's API-19 emulator image, and run the
# vendor's own /dnake/bin/init.rc (mksh -x) on top of it.
set -euo pipefail
W="$1"
W=$(cd "$W" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
K="$HOME/datasets/kernels/arm_virt"
PY="$HOME/.conda/envs/iotverify/bin/python"
G="$W/guest"

if [[ ! -d "$W/system" ]]; then
    (cd "$W" && "$PY" -I "$HERE/extract_android.py")
fi
if [[ ! -d "$G/dnake" ]]; then
    mkdir -p "$G"/{dev,sys,proc,sbin,bin,etc,lib,system,mods,tmp,data/misc/wifi,usr/bin,usr/sbin,root,run,mnt,storage,cache}
    cp -a "$W/rootfs" "$G/dnake"
    # no remote login from the lab guest
    rm -rf -- "$G/dnake/bin/.ssh"
    rm -f -- "$G/dnake/bin/dropbear" "$G/dnake/bin/scp"
    cp -a "$W/system/." "$G/system/"
    ln -s mksh "$G/system/bin/sh"
    ln -s /bin/busybox "$G/system/bin/busybox"
    cp "$W/bb/bin/busybox" "$G/bin/busybox"
    chmod 755 "$G/bin/busybox"
    ln -s busybox "$G/bin/sh"
    printf 'root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/:/bin/false\n' >"$G/etc/passwd"
    printf 'root:x:0:\nnogroup:x:65534:\n' >"$G/etc/group"
    printf '127.0.0.1 localhost\n192.168.1.90 localhost-guest\n' >"$G/etc/hosts"
    mkdir -p "$G/system/etc"
    cp "$G/etc/hosts" "$G/system/etc/"
    printf '#!/bin/sh\nexec /bin/busybox mount -t ext4 "$@"\n' >"$G/bin/mount.ext4"
    chmod 755 "$G/bin/mount.ext4"
    cp "$K"/modules/{virtio_mmio,virtio-rng,virtio_blk,virtio_net,failover,net_failover}.ko "$W"/extra/*.ko "$G/mods/"
fi
cp "$HERE/init.sh" "$G/init"
chmod 755 "$G/init"
( cd "$G" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet ) | gzip -1n >"$W/boot.cpio.gz"
sha256sum "$K/vmlinuz-6.1.0-50-armmp" "$W/boot.cpio.gz"
ls -lh "$W/boot.cpio.gz"
