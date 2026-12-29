#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/local/sbin:/usr/local/bin
export LD_LIBRARY_PATH=/lib:/usr/lib:/usr/local/lib
echo "B08-08 rdinit: loading network modules"
ulimit -c 0
for module in virtio_mmio failover net_failover virtio_net; do
    /sbin/insmod /lab/$module.ko
    echo "insmod $module rc=$?"
done
/lab/observe </dev/null >/dev/console 2>&1 &
echo "B08-08 exec /sbin/init"
exec /sbin/init
