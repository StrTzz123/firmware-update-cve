#!/usr/bin/env bash
set -euo pipefail
source "$HOME/lab_runs/B04-08/out/env.sh"
cd "$WORK"
pkg=linux-image-4.19.0-21-4kc-malta
file=pool/main/l/linux/${pkg}_4.19.249-2_mips.deb
url=https://archive.debian.org/debian
mkdir -p "$WORK/modules"
curl -q -fsSL --retry 1 --max-time 100 "$url/dists/buster/main/binary-mips/Packages.xz" -o Packages.xz
xz -dc Packages.xz | awk -v pkg="$pkg" 'BEGIN{RS=""; FS="\n"} $1=="Package: "pkg {print}' > "$OUT/kernel-package.txt"
grep -Fx "Filename: $file" "$OUT/kernel-package.txt"
curl -q -fsSL --retry 1 --max-time 160 "$url/$file" -o kernel.deb
awk '/^SHA256: /{print $2"  kernel.deb"}' "$OUT/kernel-package.txt" | sha256sum -c -
echo '2866a3f2bd33f43b3619cd10b60a9f730c3dd4384db65ab042feb1c8a521ecfb  kernel.deb' | sha256sum -c -
dpkg-deb -f kernel.deb Package Version Architecture
dpkg-deb --fsys-tarfile kernel.deb | tar -xf - --wildcards --no-same-owner './boot/vmlinux-*' './lib/modules/*/kernel/*' './lib/modules/*/modules.*'
ver=4.19.0-21-4kc-malta
cmp boot/vmlinux-$ver "$HOME/datasets/kernels/mipseb/vmlinux-$ver"
echo "Identical to server kernel vmlinux-$ver"
k=lib/modules/$ver/kernel
for module in drivers/net/mii drivers/net/ethernet/amd/pcnet32; do
    cmp "$k/$module.ko" "$HOME/datasets/kernels/mipseb/modules/${module##*/}.ko"
    echo "Matched $module.ko"
done
for module in net/llc/llc net/802/stp net/bridge/bridge; do
    cp "$k/$module.ko" modules/
    strings "$k/$module.ko" | grep -E '^depends=|^vermagic='
done
sha256sum kernel.deb boot/vmlinux-* modules/*.ko
