#!/usr/bin/env bash
set -euo pipefail
chmod u+r "$W/rootfs/run/crond.reboot" "$W/rootfs/etc/security/pam_env.conf"
mkdir -p "$W/rootfs/lab"
cp "$KDIR"/modules/{virtio_mmio,virtio-rng,failover,net_failover,virtio_net}.ko "$W/rootfs/lab/"
cp "$OUT/guest-init.sh" "$W/rootfs/lab/init"
cp "$OUT/observe.sh" "$W/rootfs/lab/observe"
chmod 755 "$W/rootfs/lab/"{init,observe}
(cd "$W/rootfs" && find . -print0 | cpio --null -o --format=newc --owner=0:0 --quiet >"$W/virt.cpio")
