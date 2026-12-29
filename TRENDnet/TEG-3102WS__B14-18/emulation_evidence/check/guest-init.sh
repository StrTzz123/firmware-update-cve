#!/bin/sh
# Only the emulated NIC and observations are added here. Boot the vendor /init as PID 1.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
(
  sleep 3
  echo '[B14:network]'
  insmod /b14/mii.ko
  insmod /b14/pcnet32.ko
  sleep 1
  ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
  echo '[B14:configured]'
  for delay in 5 15 20; do
    sleep "$delay"
    echo '[B14:state]'
    uname -a
    cat /proc/uptime
    cat /proc/1/status | grep -E '^(Name|Pid|State):'
    ps
    echo '[B14:ifconfig]'
    ifconfig -a
    echo '[B14:netstat]'
    netstat -lntup || netstat -lntu
    echo '[B14:sockets]'
    cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
    cat /proc/net/unix | grep ubus
    echo '[B14:end]'
  done
) </dev/null >/dev/console 2>&1 &
# Trace only the return status of the foreground command at end of /etc/rc.
cat >>/etc/rc <<'POST_RC'

b14_rc=$?
echo "[B14:check] Mercury.snos exit=$b14_rc"
exit "$b14_rc"
POST_RC
exec /init
