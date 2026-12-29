BB=/lab/busybox
clock() { $BB cat /proc/uptime; }
state() {
    echo '=== SRM status ==='
    clock
    $BB readlink /proc/1/exe
    $BB cat /run/synoservice/bootup_time_detail /run/synoservice/bootup_time
    $BB timeout 10 /sbin/initctl list | $BB grep -E 'running|^rc |^httpd-sys |^rc-sysinit |^dsm-services |^3rdparty-services |^topology_init '
    $BB ip addr
    $BB ps -o pid,ppid,stat,comm | $BB awk '$2 != 2'
}
listeners() {
    /bin/netstat -lntup >/lab/net 2>&1 || $BB netstat -lntu >/lab/net 2>&1
    echo '<<<NETSTAT>>>'
    $BB cat /lab/net
    echo '<<<ENDNET>>>'
}
logs() {
    for f in /var/log/upstart/rc.log /var/log/upstart/dsm-services.log /var/log/upstart/httpd-sys.log /var/log/httpd/sys-error_log /var/log/messages; do
        echo "=== $f ==="
        $BB tail -55 "$f"
    done
}
webready() { $BB netstat -lnt | $BB grep -q ':8000 '; }
# Observe vendor startup before intervening.
for n in $($BB seq 1 65); do
    $BB sleep 5
    if [ "$n" = 18 ] || [ "$n" = 45 ]; then echo '=== automatic startup during boot ==='; clock; listeners; fi
    if [ -s /run/synoservice/bootup_time ] && webready; then break; fi
done
echo '=== end of automatic startup window ==='
state
listeners
logs
if ! webready; then
    echo '=== request stock Upstart httpd-sys job ==='
    $BB timeout 80 /sbin/initctl start httpd-sys
    echo "initctl exit=$?"
    $BB sleep 5
    $BB tail -35 /var/log/upstart/httpd-sys.log
fi
if ! webready; then
    echo '=== fallback to stock httpd.conf-sys ==='
    $BB mkdir -p /var/log/httpd /run/httpd
    if /usr/bin/httpd -t -f /etc/httpd/conf/httpd.conf-sys -DSSL; then
        /usr/bin/httpd -f /etc/httpd/conf/httpd.conf-sys -DSSL
    elif /usr/bin/httpd -t -f /etc/httpd/conf/httpd.conf-sys; then
        /usr/bin/httpd -f /etc/httpd/conf/httpd.conf-sys
    fi
    $BB sleep 5
fi
if ! $BB ip -4 addr | $BB grep -q '192.168.76.10/'; then
    echo '=== restore isolated guest address ==='
    $BB ip link set eth0 up
    $BB ip addr add 192.168.76.10/24 dev eth0
fi
$BB sleep 12
echo '=== final status before guest HTTP GET ==='
state
listeners
$BB tail -30 /var/log/httpd/sys-error_log
echo '<<<PROBE>>>'
for i in $($BB seq 1 8); do
    $BB sleep 25
    clock
    $BB cat /run/synoservice/bootup_time_detail /run/synoservice/bootup_time
    $BB tail -20 /var/log/httpd/sys-error_log
    $BB tail -20 /var/log/upstart/dsm-services.log
    $BB tail -12 /var/log/messages
    listeners
    echo '<<<AFTER>>>'
done
$BB poweroff -f
