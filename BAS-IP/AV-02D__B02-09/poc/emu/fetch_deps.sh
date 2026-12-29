#!/bin/bash
# Fetch the third-party pieces the emulated guest needs (nothing is installed on
# the host; everything lands under the scratch directory given as $1):
#   - Debian busybox-static (armhf)          -> shell / utilities
#   - Debian linux-image-6.1.0-50-armmp      -> ext4, jbd2, mbcache, crc16,
#                                               crc32c_generic, binder_linux .ko
#   - Google Android API 19 armeabi-v7a image -> /system/bin/linker, mksh and
#                                               the Bionic libs the firmware's
#                                               binaries are built against
set -euo pipefail
W="$1"
cd "$W"
BB=https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armhf.deb
LX=https://deb.debian.org/debian/pool/main/l/linux/linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb
A19=https://dl.google.com/android/repository/sys-img/android/armeabi-v7a-19_r05.zip
if [[ ! -x bb/bin/busybox ]]; then
    curl -q -fsSL --retry 2 --max-time 100 "$BB" -o busybox.deb
    sha256sum busybox.deb
    dpkg-deb -x busybox.deb bb
fi
if [[ ! -f extra/ext4.ko ]]; then
    curl -q -fsSL --retry 1 --max-time 180 "$LX" -o armmp.deb
    sha256sum armmp.deb
    mkdir -p extra
    dpkg-deb --fsys-tarfile armmp.deb | tar -x -C extra --wildcards --no-same-owner \
        --no-same-permissions --strip-components=1 --transform='s#^\./.*/#./#' \
        '*/ext4.ko' '*/jbd2.ko' '*/mbcache.ko' '*/crc16.ko' '*/crc32c_generic.ko' \
        '*/binder_linux.ko' '*/vmlinuz-6.1.0-50-armmp'
    cmp extra/vmlinuz-6.1.0-50-armmp "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
    rm -f armmp.deb extra/vmlinuz-6.1.0-50-armmp
fi
if [[ ! -f system.img ]]; then
    curl -q -fsSL --retry 1 --max-time 210 "$A19" -o api19.zip
    echo 'd1a5fd4f2e1c013c3d3d9bfe7e9db908c3ed56fa  api19.zip' | sha1sum -c -
    sha256sum api19.zip
    unzip -p api19.zip '*/system.img' > system.img
    rm -f api19.zip
fi
ls -la bb/bin/busybox extra/*.ko system.img
