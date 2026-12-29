#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B09-25/_work"
export HOME=$PWD TMPDIR=$PWD/tmp PATH=/usr/bin:/bin XDG_CACHE_HOME=$PWD/cache
ver=6.12.123
curl -qfsSL --retry 2 --max-time 240 -o "linux-$ver.tar.xz" "https://mirrors.tuna.tsinghua.edu.cn/kernel/v6.x/linux-$ver.tar.xz" ||
  curl -qfsSL --retry 2 --max-time 240 -o "linux-$ver.tar.xz" "https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-$ver.tar.xz"
echo "392e4f76ff9c70efabf4dc6d35ed340934b8b8c58e1c02fe8e19c53d842d37d5  linux-$ver.tar.xz" | sha256sum -c -
curl -qfsSL --retry 2 --max-time 30 -o flex.deb 'https://mirrors.tuna.tsinghua.edu.cn/debian/pool/main/f/flex/flex_2.6.4-8.2_amd64.deb'
echo "da3fd55dbb6aff4f7b3187580813e0ef707d0c596402e37c8fd144df60003636  flex.deb" | sha256sum -c -
dpkg-deb -x flex.deb tools
tools/usr/bin/flex --version
# Extract the ARM sources, Kconfig and Makefiles; skip docs, samples' data and other CPUs.
tar -xf "linux-$ver.tar.xz" --exclude="linux-$ver/arch/[b-z]*" --exclude="linux-$ver/arch/alpha" --exclude="linux-$ver/arch/arc" --exclude="linux-$ver/arch/arm64" --exclude="linux-$ver/Documentation" --exclude="linux-$ver/tools/testing" --exclude="linux-$ver/sound/soc/codecs/*.c" --exclude="linux-$ver/drivers/net/wireless/*.c" --exclude="linux-$ver/drivers/net/ethernet/*.c" --exclude="linux-$ver/drivers/gpu/drm/*.c" --exclude="linux-$ver/drivers/media/*.c" --exclude="linux-$ver/drivers/staging/*.c" --exclude="linux-$ver/arch/arm/boot/dts/*.dts"
curl -qfsSL --retry 2 --max-time 60 -o arm-binutils.deb 'https://mirrors.tuna.tsinghua.edu.cn/debian/pool/main/b/binutils/binutils-arm-linux-gnueabi_2.44-3_amd64.deb'
curl -qfsSL --retry 2 --max-time 60 -o sframe.deb 'https://mirrors.tuna.tsinghua.edu.cn/debian/pool/main/b/binutils/libsframe1_2.44-3_amd64.deb'
echo "3c7505b0312464d82df9a6c0c5b1c19d75081f146ac0352f4c0e475dbf2d95cd  arm-binutils.deb" | sha256sum -c -
echo "38f625dfdc582717029ac3a3e97c51d994ec2e7a0e9b230c6b44e40d1276311f  sframe.deb" | sha256sum -c -
dpkg-deb -x arm-binutils.deb tools
dpkg-deb -x sframe.deb tools
tar -xf "linux-$ver.tar.xz" --wildcards "linux-$ver/Documentation/Kconfig" "linux-$ver/arch/*/Kconfig*" "linux-$ver/arch/um/scripts/*" "linux-$ver/arch/x86/entry/syscalls/*.tbl"
