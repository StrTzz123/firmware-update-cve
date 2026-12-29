#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '[lab] Loading Debian arm64 drivers'
for m in virtio_mmio failover net_failover virtio_net virtio-rng llc stp bridge mrp garp 8021q; do
 /lab/load "/lab/$m.ko"
 echo "[lab] $m rc=$?"
done
# Leave all mount decisions to the original init.
( sleep 3
  if test -c /dev/ttyAMA1; then exec > /dev/ttyAMA1 2>&1; fi
  echo '[lab] observer started'
  exec /bin/sh /lab/observe
) </dev/console &
echo '[lab] exec /init'
exec /init
