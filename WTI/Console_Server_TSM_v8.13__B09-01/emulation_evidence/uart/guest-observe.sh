#!/bin/ash
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
B=/bin/busybox
snapshot() {
 echo "=== SNAP $1 ==="
 $B cat /proc/uptime
 $B cat /proc/1/comm
 $B ps
 $B ifconfig -a
 echo "=== NETSTAT $1 ==="
 /bin/netstat -lntup
 echo "=== ENDNET $1 ==="
 if [ -f /var/log/apache/error_log ]; then $B tail -n 20 /var/log/apache/error_log; fi
 echo "=== END $1 ==="
}
$B sleep 6
snapshot early
i=0
while [ "$i" -lt 44 ]; do
 if $B pidof login >/dev/null || $B pidof server >/dev/null; then break; fi
 i=$((i+1))
 $B sleep 1
done
echo '[lab] Observing firmware initialization without manually starting server or configuring eth0'
$B sleep 14
snapshot booted
$B sleep 24
snapshot warm
$B sleep 24
snapshot native
$B grep -E '^[[:space:]]*(Listen|ServerName|DirectoryIndex|<VirtualHost|SSLEngine)' /usr/local/apache2/conf/httpd.conf
if ! /bin/netstat -lnt | $B grep -qE ':(80|443)[[:space:]]'; then
 echo '[lab] no automatic web listener after 62s, add Listen 80 to lt-httpd command line'
 /bin/lt-httpd -C 'Listen 80'
 echo "[lab] lt-httpd return $?"
fi
$B sleep 9
snapshot final
$B sleep 9
$B tail -n 10 /var/log/apache/access_log
echo '=== DONE ==='
