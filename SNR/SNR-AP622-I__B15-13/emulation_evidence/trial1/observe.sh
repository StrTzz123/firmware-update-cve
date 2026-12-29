#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '[lab] observer'
snapshot() {
  echo "=== snapshot $1 ==="
  cat /proc/uptime /proc/1/comm /tmp/sysinfo/board_name
  uname -a
  ps w
  echo "=== interfaces $1 ==="
  ifconfig -a
  echo "=== listeners $1 ==="
  netstat -lntup
  echo "=== end listeners $1 ==="
  ls -l /var/run/*socket /var/run/ubus* /var/etc/nginx /etc/config/nginx
  [ ! -d /var/etc/nginx ] || grep -Eh 'listen |root |location |index |include |uwsgi_pass ' /var/etc/nginx/*.conf
  echo "=== end snapshot $1 ==="
}
sleep 10
snapshot early
sleep 22
snapshot baseline
echo '[lab] setting test address on eth0'
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
sleep 2
snapshot forwarded
echo '[lab] ready for curl'
sleep 25
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
snapshot final
echo '[lab] collecting logread'
logread | tail -n 180
echo '[lab] done'
