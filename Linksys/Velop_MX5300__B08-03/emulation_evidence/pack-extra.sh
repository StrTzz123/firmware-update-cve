#!/usr/bin/env bash
set -euo pipefail
stage="$BASE/_work/add-$1"
mkdir -p "$stage/lab"
cp "$KDIR"/modules/{virtio_mmio,virtio-rng,failover,net_failover,virtio_net,virtio_console}.ko "$stage/lab/"
install -m 755 "$BASE/out/entry.sh" "$BASE/out/observe.sh" "$stage/lab/"
if [[ "$1" == stock ]]; then
    install -m 755 "$BASE/out/entry-stock.sh" "$stage/lab/entry.sh"
fi
if [[ -f "$BASE/out/$1-extra.sh" ]]; then
    bash "$BASE/out/$1-extra.sh" "$stage"
fi
cd "$stage"
{ cat "$BASE/_work/root.cpio.gz"
  find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --reproducible | gzip -1n
} > "$BASE/_work/boot-$1.cpio.gz"
