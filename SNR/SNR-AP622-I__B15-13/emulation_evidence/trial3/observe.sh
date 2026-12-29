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
sleep 56
snapshot baseline
echo '[lab] dmesg'
snr_factory read mac lan
dmesg | tail -n 90
if [ ! -s /etc/config/nginx ]; then
  echo '[lab] diagnostics if normal config generation did not complete'
  snr_factory read mac lan
  if [ ! -f /data/ssl/web.crt ]; then gen_certs; echo "gen_certs rc=$?"; fi
  if [ ! -s /etc/default.config ]; then wlc_def_configs; echo "wlc_def_configs rc=$?"; fi
  if [ ! -s /etc/config/nginx ]; then cli_init; echo "cli_init rc=$?"; fi
fi
echo '[lab] setting test address on eth0'
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
sleep 2
snapshot forwarded
echo '[lab] ready for curl'
sleep 20
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
snapshot final
echo '[lab] collecting logread'
logread | tail -n 180
echo '[lab] done'
