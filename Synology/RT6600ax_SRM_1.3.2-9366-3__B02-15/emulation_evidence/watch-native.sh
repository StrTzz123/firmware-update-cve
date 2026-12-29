BB=/lab/busybox
snapshot() {
    echo '=== guest snapshot ==='
    $BB cat /proc/uptime
    $BB readlink /proc/1/exe
    $BB ip addr
    $BB timeout 4 /sbin/initctl list | $BB grep -E 'running|^rc |httpd-sys |^dbus-system |^dsm-services |^rc-sysinit '
    $BB ls -l /run/synoservice/bootup_time*
    $BB cat /run/synoservice/bootup_time_detail
    echo '<<<NETSTAT>>>'
    /bin/netstat -lntup || $BB netstat -lntu
    echo '<<<ENDNET>>>'
}
$BB sleep 10
snapshot
for i in $($BB seq 1 12); do
    [ -f /run/synoservice/bootup_time ] && break
    $BB sleep 4
done
snapshot
$BB ps -o pid,ppid,stat,comm | $BB head -170
for f in /var/log/upstart/rc.log /var/log/upstart/httpd-sys.log /var/log/httpd/sys-error_log /var/log/messages; do
    echo "=== $f ==="
    $BB tail -40 "$f"
done
echo '<<<PROBE>>>'
$BB sleep 60
$BB poweroff -f
