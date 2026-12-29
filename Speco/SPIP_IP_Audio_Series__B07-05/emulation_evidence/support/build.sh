#!/usr/bin/env bash
set -euo pipefail
cd "$SUPPORT"
sha256sum -c SHA256SUMS
pkg=$WORK/deb
for archive in *.deb; do
  dpkg-deb -f "$archive" Package Version Architecture
  dpkg-deb -x "$archive" "$pkg"
done
qemu-system-arm --version
clang --version
ld.lld --version
sha256sum "$KDIR"/vmlinuz-* "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_blk}.ko
lib=$WORK/arm-libs
mkdir -p "$lib"
cp -a "$pkg"/lib/arm-linux-gnueabi/{ld-linux.so.3,libc.so.6,libm.so.6,libdl.so.2,libpthread.so.0,libgcc_s.so.1,libresolv.so.2,librt.so.1} "$lib/"
cp -a "$pkg"/usr/lib/arm-linux-gnueabi/libstdc++.so.6* "$lib/"
cd "$lib"
ln -s ld-linux.so.3 ld-uClibc.so.0
ln -s libm.so.6 libm.so.0
ln -s libdl.so.2 libdl.so.0
clang --target=arm-linux-gnueabi -march=armv6 -mfloat-abi=soft -Os -fPIC -c "$SUPPORT/compat.c" -o "$WORK/compat.o"
ld.lld -m armelf_linux_eabi -shared -soname libc.so.0 -o libc.so.0 "$WORK/compat.o" libc.so.6 libresolv.so.2
file "$pkg/bin/busybox" "$pkg/usr/bin/strace" *
sha256sum "$pkg/bin/busybox" "$pkg/usr/bin/strace" *
readelf -d libc.so.0
