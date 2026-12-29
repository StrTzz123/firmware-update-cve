#!/usr/bin/env bash
set -eu
stage="$W/overlay-$1"
mkdir -p "$stage/lab" "$stage/etc/config"
if [ "$1" = verified ]; then
  chmod --reference="$W/rootfs/etc" "$stage/etc"
  chmod --reference="$W/rootfs/etc/config" "$stage/etc/config"
fi
for module in virtio_mmio failover net_failover virtio_net virtio-rng llc stp bridge mrp garp 8021q; do
  src=$(find "$W/di/lib/modules" -name "$module.ko" -type f -print -quit)
  cp "$src" "$stage/lab/"
done
clang -target aarch64-linux-gnu -nostdlib -static -fuse-ld=lld "$O/insmod.S" -o "$stage/lab/load"
install -m 755 "$O/boot-guest.sh" "$stage/lab/boot"
install -m 755 "$O/observe.sh" "$stage/lab/observe"
test ! -e "$W/rootfs/etc/config/network"
install -m 600 "$O/network" "$stage/etc/config/network"
if [ "$1" != "system" ]; then export EARLY_NULL=1; fi
python "$O/pack.py" "$W/rootfs" "$stage" > "$W/$1.cpio"
