#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '[lab] observer'
snapshot() {
  echo "=== snapshot $1 ==="
  cat /proc/uptime /proc/1/comm /tmp/sysinfo/board_name
  uname -a
  ps w
  ls -l /etc/factory.bin /etc/default.config /etc/startup.config /tmp/running.config /data/ssl/web.crt /dev/stderr /dev/stdout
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
# Wait until the firmware reports completion or for a bounded time.
sleep 45
n=0
while [ "$n" -lt 20 ]; do
  logread > /lab/bootlog 2>/dev/null
  if grep -q 'procd: - init complete -' /lab/bootlog; then break; fi
  sleep 2
  n=$((n+1))
done
echo '[lab] boot logread'
cat /lab/bootlog
echo '[lab] end boot logread'
snapshot baseline
echo '[lab] factory LAN'
snr_factory read mac lan
echo '[lab] dmesg'
dmesg
echo '[lab] end dmesg'
echo '[lab] setting test address on eth0'
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
sleep 2
snapshot forwarded
echo '[lab] ready for curl'
sleep 16
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
snapshot final
echo '[lab] collecting logread'
logread
echo '[lab] done'
