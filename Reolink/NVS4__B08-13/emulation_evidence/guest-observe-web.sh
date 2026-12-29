#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
export LD_LIBRARY_PATH=/lib:/usr/local/lib:/usr/lib:/mnt/app
snapshot() {
 echo "=== $1 ==="
 cat /proc/uptime
 uname -a
 ifconfig -a
 echo "--- processes ---"
 ps
 echo "--- listening ---"
 netstat -lntup || netstat -lntu
 echo "--- tcp ---"
 cat /proc/net/tcp
 echo "--- mounts ---"
 cat /proc/mounts
 echo "--- runtime layout ---"
 ls -ld /mnt/tmp/index.html /mnt/tmp/nginx.conf /mnt/tmp/run /mnt/para/system.cfg /dev/ubi* /dev/watchdog /mnt/app/www/index.html
 if [ -s /mnt/tmp/nginx.conf ]; then
   echo "Generated nginx settings"
   grep -E 'listen|fastcgi_pass|set .enable_|root /mnt|rtmp_switch|ssl_certificate ' /mnt/tmp/nginx.conf
 fi
 if [ -f /mnt/tmp/index.html ]; then
   cmp /mnt/tmp/index.html /mnt/app/www/index.html.org
   echo "index cmp result=$?"
 fi
 echo "=== END $1 ==="
}
sleep 15
snapshot early
sleep 36
snapshot normal
sleep 7
cd /mnt/app || exit 1
if ! netstat -lnt | grep -Eq ':(80|443) +'; then
 echo "[LAB] testing and starting vendor nginx with generated config"
 if [ -s /mnt/tmp/nginx.conf ]; then
   ./nginx -p /mnt/tmp/ -c /mnt/tmp/nginx.conf -t &&
     ./nginx -p /mnt/tmp/ -c /mnt/tmp/nginx.conf
   echo "nginx start result=$?"
 else
   echo "Missing /mnt/tmp/nginx.conf"
 fi
else
 echo "[LAB] web listener present, no manual launch"
fi
sleep 4
snapshot late
sleep 16
snapshot final
sleep 12
echo "=== STOP ==="
sync
poweroff -f
