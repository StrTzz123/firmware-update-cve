#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/system/bin
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
stty -echo
ulimit -c 0
mkdir -p /dev/pts /dev/socket /dev/shm /data/misc/wifi /data/local/tmp
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /tmp
chmod 1777 /tmp
hostname panel
echo '=== STAGE 1: Linux on ARM virt, unmodified app binaries without /system ==='
uname -a
cat /proc/cmdline
for m in virtio_mmio failover net_failover virtio_net virtio-rng; do insmod /modules/$m.ko; done
sleep 1
ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
ip addr show
echo 'No default route. No physical storage attached.'
ls -l /dnake/bin/init.rc /dnake/bin/mini_httpd /dnake/bin/monitor /system/bin/linker /dev/block/nandf /dev/gpio /dev/graphics/fb0
/dnake/bin/init.rc
echo "init.rc without interpreter rc=$?"
/dnake/bin/mini_httpd -T utf-8 -u root -d /dnake/httpd -c '**.cgi'
echo "mini_httpd without linker rc=$?"
snapshot() {
    echo "=== PS $1 ==="
    cat /proc/uptime
    ps -o pid,ppid,stat,args | grep -v ' \['
    echo "=== NETSTAT $1 ==="
    netstat -lntu
    for s in /proc/[0-9]*/fd/*; do
        target=$(readlink "$s") || continue
        case "$target" in socket:*) pid=${s#/proc/}; pid=${pid%%/*}; echo "$target pid=$pid $(cat /proc/$pid/comm)";; esac
    done
    echo "=== END NETSTAT $1 ==="
    echo "=== SOCKETS $1 ==="
    for proto in tcp tcp6 udp udp6; do echo /proc/net/$proto; cat /proc/net/$proto; done
    echo "=== END SOCKETS $1 ==="
}
checkpoint() {
    snapshot "$1"
    echo "=== WAIT $1 ==="
    read -r -t 65 ack || :
}
snapshot initial
if [ ! -e /opt/android/bin/linker ]; then echo 'No Android runtime'; poweroff -f; sleep 90; fi
echo '=== STAGE 2: Android ARM libraries and application init ==='
cp -a /opt/android/. /system/
ln -s /bin/busybox /system/bin/sh
ln -s /bin/busybox /system/bin/busybox
ln -s /bin/busybox /system/bin/cat
ls -l /system/bin/linker /system/lib/libc.so
export ANDROID_ROOT=/system ANDROID_DATA=/data TMPDIR=/tmp TZ=GMT0
export LD_LIBRARY_PATH=/dnake/lib:/system/lib
echo '=== Android startup check (before and after installing an empty property area) ==='
/bin/strace -s 96 -o /tmp/version.trace /dnake/bin/mini_httpd -V
echo "mini_httpd -V rc=$?"
tail -n 35 /tmp/version.trace
cp /opt/empty-properties /dev/__properties__
chmod 444 /dev/__properties__
/bin/strace -s 96 -o /tmp/version2.trace /dnake/bin/mini_httpd -V
echo "mini_httpd -V with properties rc=$?"
tail -n 24 /tmp/version2.trace
mount -t tmpfs -o size=96m tmpfs /dnake/data
mkdir -p /dnake/data/cfg /dnake/data/cert /dnake/bin/cert
cat /proc/mounts | grep /dnake/data
# Keep application setup and monitor. No Android daemons, NAND, vendor modules or SSH.
sed -e '/^stop adbd/d' -e '/^mount.ext4 /d' -e '/^insmod /d' \
    -e '/^dropbear /d' -e '/^cp .*\/upgrade /d' -e '/^cp .*\/bas_upd /d' \
    -e 's|^/var/bin/prepare-fs |timeout 5 /var/bin/prepare-fs |' \
    -e 's|^/var/bin/monitor .*|/var/bin/monitor >>/tmp/apps.log 2>\&1 \&|' \
    /dnake/bin/init.rc >/tmp/app.rc
/system/bin/sh -x /tmp/app.rc
echo "app.rc exit=$?"
export PATH=$PATH:/dnake/bin
sleep 8
echo '=== APPLICATION LOG (early) ==='
head -c 8000 /tmp/apps.log
echo
snapshot monitor
if ! pidof desktop >/dev/null; then
    echo '=== monitor did not leave desktop running. Direct start of original desktop -b ==='
    /dnake/bin/desktop -b >>/tmp/desktop.log 2>&1 &
    sleep 7
    head -c 8000 /tmp/desktop.log
    echo
fi
checkpoint panel
echo '=== STAGE 3: explicit bundled mini_httpd using commented init.rc options ==='
PORT=80
if netstat -lnt | grep -q ':80 '; then PORT=8080; fi
echo "=== MINI PORT $PORT ==="
/dnake/bin/mini_httpd -T utf-8 -u root -d /dnake/httpd -c '**.cgi' -p "$PORT"
echo "mini_httpd rc=$?"
sleep 2
checkpoint mini
snapshot final
echo '=== APPLICATION LOGS ==='
for f in /tmp/apps.log /tmp/desktop.log; do
    if [ -f "$f" ]; then echo "$f"; wc -c "$f"; cat "$f"; echo; fi
done
echo '=== DONE ==='
sync
poweroff -f
sleep 90
