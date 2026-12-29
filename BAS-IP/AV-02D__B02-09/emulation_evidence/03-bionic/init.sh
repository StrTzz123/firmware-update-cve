#!/bin/sh
export PATH=/system/bin:/bin:/sbin:/usr/bin:/usr/sbin
export ANDROID_ROOT=/system ANDROID_DATA=/data HOME=/root TZ=GMT0
umask 022
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/block /dev/socket /dev/shm /data/local/tmp /data/property
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /tmp
mount -t tmpfs tmpfs /dev/shm
ln -s /proc/self/fd /dev/fd
ulimit -c 0
echo '--- B02-09 guest init ---'
uname -a
cat /proc/cmdline
for m in virtio_mmio virtio-rng failover net_failover virtio_net virtio_blk crc32c_generic crc16 mbcache jbd2 ext4 binder_linux; do
    insmod "/mods/$m.ko" || echo "module failed: $m"
done
sleep 1
ifconfig lo 127.0.0.1 up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
ln -s /dev/vda /dev/block/nandf
ls -l /dev/vda /dev/binder /dev/fb0 /dev/watchdog
# Empty KitKat system property area. No device settings are supplied.
dd if=/dev/zero of=/dev/__properties__ bs=131072 count=1
printf '\024\000\000\000\000\000\000\000PROP\253\320\156\374' | dd of=/dev/__properties__ conv=notrunc
chmod 0444 /dev/__properties__
od -tx1 -N 16 /dev/__properties__
/system/bin/sh -c 'echo "Android mksh: $KSH_VERSION"'
echo '--- original /dnake/bin/init.rc begins (mksh -x) ---'
( /system/bin/sh -x /dnake/bin/init.rc; echo "init.rc rc=$?" ) &
export LD_LIBRARY_PATH=/dnake/lib:/system/lib
export PATH=$PATH:/dnake/bin
snapshot() {
    echo "=== STATUS $1 ==="
    cat /proc/uptime
    grep dnake /proc/mounts
    ifconfig -a
    ps
    echo "=== NETSTAT $1 ==="
    /diag/ld-linux-armhf.so.3 --library-path /diag /diag/netstat -lntup || netstat -lntu
    echo "=== ENDNET $1 ==="
    echo "=== READY $1 ==="
}
sleep 18
snapshot stock
sleep 14
snapshot settled
sleep 8
if ! netstat -lnt | grep -Eq ':80[[:space:]].*LISTEN'; then
    echo '--- diagnostic only: manual mini_httpd using the commented command in init.rc ---'
    ( cd / && /dnake/bin/mini_httpd -T utf-8 -u root -d /dnake/httpd -c '**.cgi'; echo "manual mini_httpd rc=$?" ) &
    sleep 4
    snapshot manual
    sleep 10
fi
echo '--- lab guest shutting down ---'
sync
poweroff -f
while :; do sleep 10; done
