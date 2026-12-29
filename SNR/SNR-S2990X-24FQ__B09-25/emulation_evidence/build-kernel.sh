#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B09-25"
src=$PWD/out
out=${B09_LOGDIR:-$src}
cd _work
export PATH="$PWD/tools/usr/bin:/usr/bin:/bin" HOME=$PWD TMPDIR=$PWD/tmp XDG_CACHE_HOME=$PWD/cache
export LD_LIBRARY_PATH="$PWD/tools/usr/lib/x86_64-linux-gnu"
export KBUILD_BUILD_VERSION=2 ARCH=arm CROSS_COMPILE=arm-linux-gnueabi- KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=virt KBUILD_BUILD_TIMESTAMP='2026-12-28 00:00:00 +0000'
clang --version
arm-linux-gnueabi-ld -V
cd linux-6.12.123
make CC=clang KCONFIG_ALLCONFIG="$src/virt-be.fragment" allnoconfig
cp .config "$out/virt-be.config"
grep -E 'CONFIG_(CPU_BIG_ENDIAN|CPU_ENDIAN_BE8|ARCH_VIRT|BINFMT_ELF|SERIAL_AMBA_PL011_CONSOLE|VIRTIO_NET|VIRTIO_MMIO|JFFS2_FS|MTD_MTDRAM|UBIFS_FS|ARM_PATCH_PHYS_VIRT|ARM_GIC|AUTO_ZRELADDR)=' .config
grep -q '^CONFIG_CPU_ENDIAN_BE8=y' .config
make CC=clang -j16 zImage
file arch/arm/boot/zImage vmlinux
sha256sum arch/arm/boot/zImage
cp arch/arm/boot/zImage "$out/virt-be.zImage"
