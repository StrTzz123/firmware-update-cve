#!/lab/busybox sh
BB=/lab/busybox
$BB mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
$BB --install -s /lab/bin
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/syno/sbin:/usr/syno/bin:/lab/bin HOME=/
$BB mount -t proc proc /proc
$BB mount -t sysfs sysfs /sys
$BB mkdir -p /dev/pts /dev/shm /run /tmp /var/log/httpd /run/httpd
$BB mount -t devpts devpts /dev/pts
if [ -s /lab/epoch ]; then
    $BB date -u -s "@$($BB cat /lab/epoch)"
    $BB insmod /lab/virtio-rng.ko
    $BB ls -l /dev/hwrng
fi
$BB hostname SynologyRouter
$BB ip link set lo up
$BB ip link set eth0 up
$BB ip addr add 192.168.76.10/24 dev eth0
echo '=== SRM with sample data overlay and Ubuntu kernel ==='
$BB uname -a
$BB cat /etc/VERSION
$BB grep '^unique=' /etc/synoinfo.conf
$BB ls -l /sbin/init /usr/bin/httpd /lib/ld-linux-aarch64.so.1
cd /
echo '=== sample hashes in guest ==='
$BB sha256sum -c /lab/overlay.sha256 | $BB tee /lab/check | $BB grep -v ': OK$'
$BB grep -c ': OK$' /lab/check
echo '=== starting SRM PID 1 ==='
/lab/busybox sh /lab/watch </dev/null >/dev/console 2>&1 &
exec /sbin/init --verbose
