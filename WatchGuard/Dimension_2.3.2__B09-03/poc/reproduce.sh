#!/bin/sh
# Rebuild and re-run the full-system emulation of WatchGuard Dimension 2.3.2 (B09-03) from the
# original firmware file.  Nothing from the firmware is executed on the host: the vendor code only
# runs inside the qemu-system-x86_64 guest.
#
# usage: reproduce.sh <watchguard-dimension_2_3_2_apt.tgz> <work_dir> [cache_dir]
#   work_dir   : scratch directory (several GB); delete it afterwards
#   cache_dir  : optional directory that already holds dl_base/, dl_kernel/, dl_pkgs/ (skips downloads)
# needs: qemu-system-x86_64 (KVM optional), dpkg-deb, tar, xz, curl, python3
set -eu
FW=$(readlink -f "$1"); WD=$(readlink -m "$2"); CACHE=${3:-}
HERE=$(cd "$(dirname "$0")" && pwd)
MIRROR=http://mirrors.tuna.tsinghua.edu.cn/ubuntu
KERN=pool/main/l/linux-signed/linux-image-5.4.0-216-generic_5.4.0-216.236_amd64.deb

[ -f "$FW" ] || { echo "firmware not found: $FW"; exit 1; }
echo "sha256($FW) = $(sha256sum "$FW" | cut -d' ' -f1)   (expected 6e0b32a5cf242eb31f6cf46d3fa45ba0211a1ff750edcb83194387b9e2a220d1)"
mkdir -p "$WD/unpack" "$WD/dl_base" "$WD/dl_kernel" "$WD/dl_pkgs" "$WD/deb_data" "$WD/scripts" "$WD/payload" "$WD/vm"
cp "$HERE"/scripts/* "$WD/scripts/"; cp -r "$HERE"/payload/. "$WD/payload/"; cp "$HERE/vm/init" "$WD/vm/init"; chmod 755 "$WD/vm/init"

# 1. unpack the firmware (APT repository tarball -> pool .deb -> application payload)
tar -xzf "$FW" -C "$WD/unpack"
dpkg-deb -x "$WD"/unpack/pool/main/watchguard_dimension_2_3_2_amd64.deb "$WD/deb_data"

# 2. guest building blocks: Ubuntu 20.04 base rootfs, focal kernel, 4 small distro packages
if [ -n "$CACHE" ]; then cp -r "$CACHE"/dl_base/* "$WD/dl_base/"; cp -r "$CACHE"/dl_kernel/* "$WD/dl_kernel/"; cp -r "$CACHE"/dl_pkgs/* "$WD/dl_pkgs/"
else
  curl -fsS -o "$WD/dl_base/ubuntu-base-20.04.5-base-amd64.tar.gz" http://mirrors.tuna.tsinghua.edu.cn/ubuntu-cdimage/ubuntu-base/releases/20.04/release/ubuntu-base-20.04.5-base-amd64.tar.gz
  curl -fsS -o "$WD/dl_base/Packages_focal.xz" "$MIRROR/dists/focal/main/binary-amd64/Packages.xz"
  curl -fsS -o "$WD/dl_kernel/$(basename "$KERN")" "$MIRROR/$KERN"
  python3 -I "$WD/scripts/dl_pkg.py" --index "$WD/dl_base/Packages_focal.xz" --out "$WD/dl_pkgs" --rootfs "$WD/.throwaway" file libmagic1 libmagic-mgc lsb-release
fi
echo "60e216b60947653dc8989be3821380268315b99b2959c29882781541bfe5a426  $WD/dl_base/ubuntu-base-20.04.5-base-amd64.tar.gz" | sha256sum -c
echo "9ab123036173136d766f49cbcd7decb7ab3da629985abd2c7b12a733b1601514  $WD/dl_kernel/$(basename "$KERN")" | sha256sum -c
mkdir -p "$WD/dl_kernel/kx" && dpkg-deb -x "$WD/dl_kernel/$(basename "$KERN")" "$WD/dl_kernel/kx"

# 3. PoC packages (appliance-state stub + attacker-built .deb files), guest rootfs, initramfs
sh "$WD/scripts/make_debs.sh" "$WD/payload"
python3 -I "$WD/scripts/build_vm.py" "$WD" --fresh

# 4. boot: one VM, serial console (the PoC transcript) on stdout, guest powers off by itself
sh "$WD/scripts/run_vm.sh" "$WD" 240
