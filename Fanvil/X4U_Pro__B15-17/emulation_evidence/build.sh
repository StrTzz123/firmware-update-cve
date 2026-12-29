#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B15-17"
base=$PWD
kdir="$HOME/datasets/kernels/arm_virt"
dest="$base/_work/stage"
mkdir -p "$dest/lab"
cp -a _work/rootfs/. "$dest/"
cp -a _work/part2/. "$dest/config/"
cp -a _work/part3/. "$dest/customer/"
cp -a _work/part3/userdata/. "$dest/userdata/"
cp "$kdir"/modules/{failover,net_failover,virtio_net,virtio_mmio,virtio-rng}.ko "$dest/lab/"
install -m 0755 out/init.virt "$dest/init"
install -m 0755 out/observe.sh "$dest/lab/observe"
bash out/pack.sh
