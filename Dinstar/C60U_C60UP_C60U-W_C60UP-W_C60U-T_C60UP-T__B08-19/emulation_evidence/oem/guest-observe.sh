#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mode=$(cat /lab/mode)
snap() {
    echo "=== SNAP $1 ==="
    cat /proc/uptime
    grep '^Model=' /config/Static/System/General.conf
    sha256sum /app/resources/www/htdocs/index.html /app/resources/www/htdocs/js/common.js
    ps
    ip addr show
    ip route
    echo "=== NETSTAT $1 ==="
    netstat -lntu
    echo "=== ENDNET $1 ==="
    for f in /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6; do
        echo "--- $f"
        cat "$f"
    done
    ls -l /proc/[0-9]*/fd/ 2>/dev/null | awk '/^\/proc\//{p=$0} /socket:\[/{print p,$0}'
    cat /proc/mounts
    ls -ld /etc/init.d/S40_network_init /etc/init.d/S81phone /config/Web/lighttp/custom_new.conf /dev/configdata
    for log in /tmp/lighttpd_error.log /tmp/Messages /var/log/messages; do
        if [ -f "$log" ]; then echo "--- $log"; tail -n 45 "$log"; fi
    done
    echo "=== ENDSNAP $1 ==="
}
echo "=== OBSERVE $mode ==="
sleep 8
snap first
sleep 12
snap auto
echo '=== PROBE auto ==='
sleep 12
if [ "$mode" != native ] && [ "$mode" != baseline ]; then
    export LD_LIBRARY_PATH=/lib:/usr/lib:/app/lib:/basic/lib
    if ! ip -4 addr show dev eth0 | grep -q '192.168.76.10/'; then
        echo '[lab] reapply lab IPv4 address'
        ip link set eth0 up
        ip addr add 192.168.76.10/24 dev eth0
    fi
    if ! pidof lighttpd; then
        echo '[lab] no lighttpd at 32s; requesting firmware lighttpd with its own config'
        /app/bin/lighttpd -tt -f /app/config/web/lighttpd.conf -m /app/lib/
        echo "config test exit=$?"
        /app/bin/lighttpd -D -f /app/config/web/lighttpd.conf -m /app/lib/ &
        sleep 5
    else
        echo '[lab] lighttpd already running'
    fi
    snap web
    echo '=== PROBE web ==='
    sleep 12
    echo '=== GUEST LOOPBACK GET / ==='
    busybox wget -T 4 -S -O - http://127.0.0.1/
    echo "wget exit=$?"
    echo '=== END GUEST LOOPBACK ==='
fi
if [ "$mode" = oem ]; then
    sleep 18
    echo '=== PROBE late ==='
    sleep 6
fi
snap last
echo '=== DMESG TAIL ==='
dmesg | tail -65
echo '=== COMPLETE ==='
