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
   grep -E 'listen|fastcgi_pass|enable_http|http_flag|return 500|return 302|root /mnt|rtmp_switch|ssl_certificate ' /mnt/tmp/nginx.conf
 fi
 if [ -s /mnt/tmp/lab.conf ]; then
   echo "Lab template settings"
   grep -E 'listen|fastcgi_pass|set .enable_|root /mnt|rtmp_switch' /mnt/tmp/lab.conf
 fi
 if [ -f /mnt/tmp/index.html ]; then
   cmp /mnt/tmp/index.html /mnt/app/www/index.html.org
   echo "index cmp result=$?"
 fi
 echo "=== END $1 ==="
}
sleep 16
snapshot early
sleep 28
snapshot normal
sleep 8
cd /mnt/app || exit 1
if ! netstat -lnt | grep -Eq ':(80|443) +'; then
 echo "[LAB] rendering vendor template into /mnt/tmp/lab.conf"
 mkdir -p /mnt/tmp/logs /mnt/tmp/run
 [ -s /mnt/tmp/mime.types ] || cp nginx_conf/conf/mime.types /mnt/tmp/
 for flag in 0 off; do
   sed -e 's/_RTMP_PORT_/127.0.0.1:1935/g' -e "s/_ENABLE_RTMP_/$flag/g" \
     -e 's/_HTTP_PORT_/80/g' -e 's/_HTTPS_PORT_/443/g' \
     -e 's/_ENABLE_HTTP_/1/g' -e 's/_ENABLE_HTTPS_/1/g' \
     nginx_conf/conf/nginx.conf >/mnt/tmp/lab.conf
   if ./nginx -p /mnt/tmp/ -c /mnt/tmp/lab.conf -t; then
     ./nginx -p /mnt/tmp/ -c /mnt/tmp/lab.conf
     echo "[LAB] nginx start result=$? RTMP flag=$flag"
     break
   fi
 done
else
 echo "[LAB] web listener present, no manual launch"
fi
sleep 4
snapshot late
sleep 20
snapshot final
sleep 13
echo "=== STOP ==="
sync
poweroff -f
