#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B15-13/_work"
mkdir -p drivers extra
( cd drivers; gzip -dc ../debian/initrd.gz | cpio -idm --quiet --no-absolute-filenames 'lib/modules/*/virtio_mmio.ko' 'lib/modules/*/failover.ko' 'lib/modules/*/net_failover.ko' 'lib/modules/*/virtio_net.ko' 'lib/modules/*/bridge.ko' 'lib/modules/*/8021q.ko' 'lib/modules/*/stp.ko' 'lib/modules/*/llc.ko' 'lib/modules/*/mrp.ko' 'lib/modules/*/garp.ko' )
find drivers -type f -name '*.ko' -exec cp -t extra {} +
for f in extra/*.ko; do echo "$f"; strings "$f" | grep '^depends='; done
