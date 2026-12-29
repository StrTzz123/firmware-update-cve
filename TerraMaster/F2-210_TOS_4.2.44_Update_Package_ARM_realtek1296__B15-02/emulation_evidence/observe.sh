#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
snapshot() {
    echo "=== B15 $1 BEGIN ==="
    cat /proc/uptime
    uname -a
    echo "PID 1:"
    cat /proc/1/comm
    readlink /proc/1/exe
    ifconfig -a
    echo "=== B15 netstat $1 BEGIN ==="
    netstat -lntup || netstat -lntu
    netstat -lx | grep -E 'php|ubus|redis'
    echo "=== B15 netstat $1 END ==="
    ls -l /tmp/php-fpm1.sock /usr/www/index.php /tmp/databack/complete
    ps -e -o pid,ppid,stat,comm
    echo "=== B15 $1 END ==="
}
sleep 8
snapshot early
sleep 24
snapshot native
echo '=== B15 procd checks ==='
cat /proc/1/wchan; echo
cat /proc/mounts | grep -E ' / | /tmp | /var | /dev | /proc | /sys '
netstat -xa | grep ubus
timeout 5 ubus -t 3 list system
rc=$?
echo "system bus query rc=$rc"
# Wait for the firmware's own readiness flag. Never start services here.
n=0
while [ "$n" -lt 35 ]; do
    if [ -f /tmp/databack/complete ] && [ -S /tmp/php-fpm1.sock ] && pidof nginx >/dev/null; then
        echo '=== B15 firmware readiness flag present ==='
        break
    fi
    n=$((n+1))
    sleep 2
done
sleep 8
snapshot ready
sleep 34
snapshot late
for log in /var/log/nginx/access.log /var/log/nginx/error.log /var/log/php7-fpm.log; do
    [ -f "$log" ] || continue
    echo "=== $log ==="
    tail -n 18 "$log"
done
echo '=== B15 service startup messages ==='
if [ -f /var/log/messages ]; then
    grep -E 'procd.*(init complete| - init -|Connected to ubus|rc.d/)|nginx.*(emerg|error)|php-fpm.*ERROR' /var/log/messages | tail -n 40
fi
dmesg | grep -E 'procd: (- |Connected|running /etc/rc.d/)|[Vv]ersion magic|init: - |RAID|bootdev' | tail -n 55
echo '=== B15 observation finished ==='
