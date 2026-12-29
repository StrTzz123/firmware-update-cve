#!/bin/bash
# Stage the emulated guest for the BAS-IP AV-04SD (B16-24) PoC and pack it into
# an initramfs.   build_guest.sh <W> <POCDIR>
#   <W>/unpack/rootfs  unpacked firmware (poc/unpack_cramfs.py)
#   <W>/deps          busybox.deb, android19.zip / system.img, vendor-ota.img (poc/emu/fetch_deps.sh)
#   <POCDIR>          attacker bundle from poc/craft_ota.py (goes to /lab in the guest)
#
# The firmware image is only the /dnake application partition (Android 4.4
# "KitKat" userland on an Allwinner SoC): no kernel, no /system. We therefore
# boot the Debian armmp kernel from ~/datasets/kernels, add the Bionic linker,
# mksh and libraries taken from Google's API-19 emulator image, and run the
# vendor's own /dnake/bin/init.rc (mksh -x) unmodified on top of it.
set -euo pipefail
W="$1"; POC="$2"
W=$(cd "$W" && pwd); POC=$(cd "$POC" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
K="$HOME/datasets/kernels/arm_virt"
PY="$HOME/.conda/envs/iotverify/bin/python"
G="$W/guest"
mkdir -p "$W/deps"
if [[ ! -x "$W/deps/bb/bin/busybox" ]]; then
    echo "2f68dbeaebeda49f3cde34ac421d5add85fb1c837ff7c4a4971945340d9d66ff  $W/deps/busybox.deb" | sha256sum -c -
    dpkg-deb -x "$W/deps/busybox.deb" "$W/deps/bb"
fi
if [[ ! -f "$W/deps/system.img" ]]; then
    unzip -p "$W/deps/android19.zip" '*/system.img' > "$W/deps/system.img"
fi
if [[ ! -d "$W/deps/system" ]]; then
    (cd "$W/deps" && "$PY" -I "$HERE/extract_android.py")
fi
if [[ ! -d "$G/dnake" ]]; then
    mkdir -p "$G"/{dev,sys,proc,sbin,bin,etc,lib,system,mods,tmp,data/misc/wifi,usr/bin,usr/sbin,root,run,mnt,storage,cache}
    cp -a "$W/unpack/rootfs" "$G/dnake"
    # no remote login from the lab guest (dropbear line of init.rc then fails harmlessly)
    rm -rf -- "$G/dnake/bin/.ssh"
    rm -f -- "$G/dnake/bin/dropbear" "$G/dnake/bin/scp"
    cp -a "$W/deps/system/." "$G/system/"
    ln -s mksh "$G/system/bin/sh"
    ln -s /bin/busybox "$G/system/bin/busybox"
    cp "$W/deps/bb/bin/busybox" "$G/bin/busybox"
    chmod 755 "$G/bin/busybox"
    ln -s busybox "$G/bin/sh"
    printf 'root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/:/bin/false\n' >"$G/etc/passwd"
    printf 'root:x:0:\nnogroup:x:65534:\n' >"$G/etc/group"
    printf '127.0.0.1 localhost\n192.168.1.90 localhost-guest\n' >"$G/etc/hosts"
    mkdir -p "$G/system/etc"
    cp "$G/etc/hosts" "$G/system/etc/"
    # lab stand-in: on the device /dnake/data is ext4 on /dev/block/nandf; here a tmpfs
    printf '#!/bin/sh\necho "[lab] mount.ext4 $*: /dnake/data is a tmpfs stand-in"\n' >"$G/bin/mount.ext4"
    chmod 755 "$G/bin/mount.ext4"
    cp "$K"/modules/{virtio_mmio,virtio-rng,virtio_blk,virtio_net,failover,net_failover}.ko "$G/mods/"
    # attacker bundle + the vendor's own OTA package (control sample), served by the rogue server
    mkdir -p "$G/lab"
    cp "$POC"/version.json "$POC"/poc-ota.img "$POC"/poc-wrongpwd.img "$POC"/ota.img "$G/lab/"
    cp "$W/deps/vendor-ota.img" "$G/lab/vendor-ota.img"
    chmod 644 "$G"/lab/*
fi
cp "$HERE/init.sh" "$G/init"
chmod 755 "$G/init"
( cd "$G" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet ) | gzip -1n >"$W/boot.cpio.gz"
sha256sum "$K/vmlinuz-6.1.0-50-armmp" "$W/boot.cpio.gz" "$G/dnake/bin/bas_upd" "$G/lab/"*
ls -lh "$W/boot.cpio.gz"
