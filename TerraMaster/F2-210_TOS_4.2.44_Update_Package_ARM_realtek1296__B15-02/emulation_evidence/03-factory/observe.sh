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
if [ "$rc" = 0 ]; then
    sleep 26
    snapshot after_rc
fi
if ! pidof nginx >/dev/null; then
    echo '=== B15 assisted start of vendor init scripts ==='
    mkdir -p /var/run /var/log /var/lock /var/state /tmp/session /tmp/databack /tmp/.uci
    for script in /etc/init.d/nginx /etc/init.d/php7-fpm /etc/init.d/redis; do
        echo "+ $script start"
        timeout 10 "$script" start
        echo "$script rc=$?"
    done
    /usr/sbin/nginx -t
    /usr/sbin/php-fpm -t -R -y /etc/nginx/php-fpm.conf -c /etc/nginx/php.ini
fi
ifconfig lo 127.0.0.1 up
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
sleep 5
snapshot ready
sleep 32
snapshot late
for log in /var/log/nginx/access.log /var/log/nginx/error.log /var/log/php7-fpm.log; do
    [ -f "$log" ] || continue
    echo "=== $log ==="
    tail -n 18 "$log"
done
echo '=== B15 observation finished ==='
