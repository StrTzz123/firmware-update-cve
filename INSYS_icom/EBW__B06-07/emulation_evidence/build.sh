#!/usr/bin/env bash
set -euo pipefail
cd "$WORK/linux-6.1.100"
export PATH="$WORK/toolchain/usr/bin:/usr/bin:/bin"
export ARCH=arm LLVM=1 KBUILD_BUILD_USER=lab KBUILD_BUILD_HOST=qemu KBUILD_BUILD_TIMESTAMP='2024-07-18 00:00:00 +0000'
date -Is
make -j8 KCONFIG_ALLCONFIG="$OUT/arm-min.config" allnoconfig
cp .config "$OUT/kernel.config"
grep -E 'ARCH_VIRT|CONFIG_OABI_COMPAT|NWFPE|VIRTIO_NET|PL011|VIRTIO_MMIO|AEABI|ARCH_MULTI_V7|CONFIG_ARM_THUMB|CONFIG_BLK_DEV_INITRD|CONFIG_KUSER|CONFIG_BRIDGE=' .config
grep -q '^CONFIG_OABI_COMPAT=y' .config
make -j16 zImage
date -Is
cp arch/arm/boot/zImage "$OUT/zImage-6.1.100-oabi"
sha256sum "$OUT/zImage-6.1.100-oabi"
echo DONE
