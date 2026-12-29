#!/usr/bin/env bash
set -euo pipefail
cd "$W"
mode=$1
mkdir -p helpers/lab/bin
cp tools/usr/bin/busybox helpers/lab/
install -m 0755 "$O/guest-init.sh" helpers/lab/init
install -m 0755 "$O/watch-$mode.sh" helpers/lab/watch
cp "$O/overlay.sha256" helpers/lab/
if [[ "$mode" == extended || "$mode" == steady ]]; then
  zstd -qd -c tools/lib/modules/6.8.0-31-generic/kernel/drivers/char/hw_random/virtio-rng.ko.zst > helpers/lab/virtio-rng.ko
  date +%s > helpers/lab/epoch
else
  rm -f helpers/lab/{epoch,virtio-rng.ko}
fi
if [[ ! -s overlay.cpio.gz ]]; then
  "$PY" "$O/build-base.py" --overlay | gzip -1 > overlay.cpio.gz
fi
(cd helpers && find lab -print0 | LC_ALL=C sort -z | cpio --null --create -H newc --owner=0:0) | gzip -1 > helpers.cpio.gz
cat srm.cpio.gz overlay.cpio.gz helpers.cpio.gz > "$mode.cpio.gz"
