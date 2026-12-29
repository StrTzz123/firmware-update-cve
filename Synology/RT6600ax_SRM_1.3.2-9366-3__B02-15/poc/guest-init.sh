#!/lab/busybox sh
# B02-15 PoC run: prepare /proc /sys /dev and hand over to the vendor /sbin/init (Upstart).
BB=/lab/busybox
$BB mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
$BB --install -s /lab/bin
export PATH=/sbin:/bin:/usr/sbin:/usr/bin:/usr/syno/sbin:/usr/syno/bin:/lab/bin HOME=/
$BB mount -t proc proc /proc
$BB mount -t sysfs sysfs /sys
$BB mkdir -p /dev/pts /dev/shm /run /tmp /var/log/httpd /run/httpd
$BB mount -t devpts devpts /dev/pts
$BB hostname SynologyRouter
echo '=== B02-15 PoC: SRM base + sample overlay + /smallupd@te staging dir ==='
$BB uname -a
$BB cat /etc/VERSION
$BB grep '^unique=' /etc/synoinfo.conf
cd /
echo "overlay files OK: $($BB sha256sum -c /lab/overlay.sha256 2>/dev/null | $BB grep -c ': OK$')"
echo '=== /smallupd@te as staged (what the device updater would have extracted) ==='
$BB ls -la /smallupd@te
/lab/busybox sh /lab/watch </dev/null >/dev/console 2>&1 &
echo '=== starting vendor SRM PID 1 ==='
exec /sbin/init --verbose
