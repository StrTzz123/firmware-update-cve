#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin HOME=/root
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
ulimit -c 0
echo '=== INIT ==='
uname -a
for i in virtio_mmio failover net_failover virtio_net virtio-rng; do insmod /kmods/$i.ko; done
if test -f /kmods/softdog.ko; then
    insmod /kmods/softdog.ko soft_margin=90
    ls -l /dev/watchdog*
fi
ifconfig lo up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
ifconfig -a
echo '=== dependencies of the extracted application ==='
LD_TRACE_LOADED_OBJECTS=1 /opt/app.reference
/opt/board-init.sh
echo '=== guest-only 4.4.143 version metadata (synthetic, kernel unchanged) ==='
echo 'Linux version 4.4.143 (builder@lab) (gcc version 6.3.1 20170404 (Linaro GCC 6.3-2017.05) ) #1 SMP PREEMPT Fri May 31 16:16:47 CST 2024' > /opt/legacy-version
mount -o bind /opt/legacy-version /proc/version
cat /proc/version
echo '=== original rc.start ==='
cd /
/flash/etc/rc.start &
rc=$!
sleep 2
echo "rc.start pid=$rc"
for n in $(seq 1 45); do
    if ! kill -0 "$rc" 2>/dev/null; then break; fi
    sleep 1
done
if ! kill -0 "$rc" 2>/dev/null; then wait "$rc"; echo "rc.start exit=$?"; else echo 'rc.start still running'; fi
sleep 2
echo '=== verify extracted app and web files ==='
ls -l /tmp/app /tmp/web/Login.htm /tmp/web/UpgradeStatus.htm
sha256sum /tmp/app /opt/app.reference
if [ -e /tmp/app ]; then
    LD_TRACE_LOADED_OBJECTS=1 /tmp/app
fi
echo '=== first process snapshot ==='
ps
echo '=== FIRST_NETSTAT ==='
netstat -lntu
echo '=== END_FIRST ==='
echo '=== Waiting for guest TCP 80 (at most 75 seconds) ==='
for n in $(seq 1 75); do
    if netstat -lnt | grep -qE ':80[[:space:]]'; then echo "TCP 80 seen, poll=$n"; break; fi
    sleep 1
done
sleep 4
echo '=== second process snapshot ==='
ps
ifconfig -a
echo '=== NETSTAT ==='
netstat -lntu
echo '=== END_NETSTAT ==='
echo '=== HTTP_WINDOW ==='
sleep 55
echo "=== RECHECK ==="
sleep 14
echo '=== final process snapshot ==='
ps
echo '=== SOCKET OWNERS ==='
for f in /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6; do
    echo "$f"
    awk 'NR==1 || $4=="0A" || $4=="07"' "$f"
done
for p in /proc/[0-9]*; do
    if test -d "$p/fd"; then
        sockets=$(ls -l "$p/fd" 2>/dev/null | grep 'socket:\[')
        if test -n "$sockets"; then echo "$p $(cat "$p/comm")"; echo "$sockets"; fi
    fi
done
echo '=== END_SOCKET_OWNERS ==='
echo '=== LAST_NETSTAT ==='
netstat -lntu
echo '=== END_LAST ==='
echo '=== DONE ===' 
sync
poweroff -f
sleep 30
