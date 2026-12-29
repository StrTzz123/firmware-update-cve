#!/usr/bin/env bash
# Build the bwrap jail for the B10-05 qemu-user PoC.  Run from this directory (after getpkgs.sh).
#
#   jail1/  root of the emulated device as seen by the vendor code
#     qemu-arm                       static x86-64 qemu-user 10.2.1 (copy of /usr/bin/qemu-arm)
#     lib/, usr/lib/                 Debian 12 armel glibc 2.36 / libgcc / libssl1.0.0 (soft-float EABI5,
#                                    the ABI of the firmware's interpreter /lib/ld-linux.so.3)
#     bin/busybox                    Debian busybox-static 1.35 armel   (stands in for the device toolbox)
#     bin/wrap + applet symlinks     native re-entry wrapper (see wrap.c)
#     mnt/mtd/                       the application partition exactly as shipped in 1.2.1.2.pkg
#       ipc/ipc_server               vendor ELF (from the zip-wrapped mnt/mtd/ipc/ipc_server), unmodified
#       ipc/upgrade.real             vendor updater ELF, unmodified
#       ipc/upgrade                  2-line stand-in script (see below): re-enters qemu for upgrade.real
#                                    (the guest shell cannot execve an ARM ELF without binfmt)
#     drv.so                         driver.c  (LD_PRELOAD'd constructor, calls ipc_server@0x115e0)
#   seed/   pristine copies of the two writable areas (bin/, mnt/mtd/ipc/) used to reset the jail
set -eu
cd "$(dirname "$0")"
U=${UNPACK:-../_unpack}                                 # unpack dir made by extract_pkg.py / unzip_inner.py
APP=$U/rootfs/mnt/mtd
RT=runtime/lib/arm-linux-gnueabi            # getpkgs.sh output (run getpkgs.sh here first)
chmod -R u+rwX build jail1 seed jail2 2>/dev/null || true
rm -rf build jail1 seed jail2
mkdir -p build

clang --target=arm-linux-gnueabi -march=armv5te -mfloat-abi=soft -fPIC -shared -nostdlib -fuse-ld=lld -O1 -Wall \
      -Wl,--build-id=none -o build/drv.so driver.c
clang -static -O1 -Wall -o build/wrap wrap.c

J=jail1
mkdir -p $J/lib $J/usr/lib $J/bin $J/dev $J/tmp $J/mnt/mtd/ipc/tmpfs $J/poc
cp $RT/ld-linux.so.3 $RT/libc.so.6 $RT/libm.so.6 $RT/librt.so.1 $RT/libpthread.so.0 $RT/libdl.so.2 \
   $RT/libgcc_s.so.1 $J/lib/
cp runtime/usr/lib/arm-linux-gnueabi/libcrypto.so.1.0.0 runtime/usr/lib/arm-linux-gnueabi/libssl.so.1.0.0 $J/usr/lib/
cp /usr/bin/qemu-arm $J/qemu-arm
cp build/drv.so $J/drv.so
cp -a $APP/ipc/. $J/mnt/mtd/ipc/                        # application partition as shipped in the .pkg
cp $APP/config_8126 $APP/gmdvr_mem.cfg $J/mnt/mtd/
cp $U/ipc_server $J/mnt/mtd/ipc/ipc_server      # the ELF the device's `run` script unzips from the wrapper
cp $J/mnt/mtd/ipc/upgrade $J/mnt/mtd/ipc/upgrade.real
printf '#!/bin/sh\nexec /qemu-arm -L / -U LD_PRELOAD /mnt/mtd/ipc/upgrade.real "$@"\n' > $J/mnt/mtd/ipc/upgrade
cp runtime/bin/busybox $J/bin/busybox
cp build/wrap $J/bin/wrap
for a in sh sleep rm mv cp chmod sync ps grep awk kill killall unzip ls cat echo mkdir uname; do
    ln -sf wrap $J/bin/$a
done
chmod 755 $J/qemu-arm $J/bin/busybox $J/bin/wrap $J/mnt/mtd/ipc/ipc_server $J/mnt/mtd/ipc/upgrade $J/mnt/mtd/ipc/upgrade.real
find $J/mnt/mtd -type f -exec chmod a+x {} +             # the updater ends with chmod -R a+x /mnt/mtd/ipc/*
mkdir -p seed/mnt
cp -a $J/bin seed/bin
cp -a $J/mnt/mtd seed/mnt/mtd
file build/drv.so $J/bin/busybox $J/bin/wrap | cut -c1-140
echo "jail built"
