#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/local/sbin:/usr/local/bin
export LD_LIBRARY_PATH=/lib:/usr/lib:/usr/local/lib
echo "B08-08 rdinit: loading network modules"
ulimit -c 0
for module in virtio_mmio failover net_failover virtio_net; do
    /sbin/insmod /lab/$module.ko
    echo "insmod $module rc=$?"
done
/bin/ln -s /usr/local /ffs0/.phone.d
echo 'B08-08 diagnostic boot: run launchapp without concurrent polyupdater'
/bin/mv /etc/rcS.d/S45polyLauncher /lab/S45polyLauncher
/lab/observe </dev/null >/dev/console 2>&1 &
echo "B08-08 exec /sbin/init"
exec /sbin/init
