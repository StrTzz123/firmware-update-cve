#!/bin/sh
# Runs via BusyBox init immediately after the original /etc/init.sh.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
cd /
exec </dev/console >/dev/console 2>&1
echo '=== GUEST SETUP ==='
cat /proc/version /proc/cmdline
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
echo "eth0 setup exit=$?"
ifconfig -a
cat /proc/modules /proc/mounts
ls -l /nos /nos_console /dev/intdrv /dev/reservedramdrv /dev/linux-user-bde /dev/ftla1 /dev/ftlb1
echo '=== END GUEST SETUP ==='
snapshot() {
  echo "=== BEGIN $1 ==="
  cat /proc/uptime
  ps
  if [ -e /lab/check ]; then
    echo "nos pid=$npid"
    if [ -d "/proc/$npid" ]; then
      grep -E '^(Name|State|Pid|PPid|Threads|voluntary_ctxt_switches):' "/proc/$npid/status"
      printf 'wchan='
      cat "/proc/$npid/wchan"
      echo
    fi
    ifconfig eth0
  fi
  echo '=== SOCKETS ==='
  /bin/busybox netstat -lntup
  if command -v ss >/dev/null 2>&1; then ss -lntup; else echo 'guest ss unavailable'; fi
  for proto in tcp tcp6 udp udp6; do
    echo "=== TABLE $proto ==="
    cat "/proc/net/$proto"
    echo "=== TABLE END $proto ==="
  done
  echo "=== END $1 ==="
}
observe() {
  sleep 4
  snapshot early
  if [ -e /lab/check ]; then sleep 62; else sleep 6; fi
  echo '=== CURL NOW ==='
  sleep 12
  snapshot late
  echo '=== OBSERVER DONE ==='
}
if [ -e /lab/check ]; then
  ulimit -c 0
  echo '=== START /nos ==='
  ./nos &
  npid=$!
  echo "nos pid=$npid"
  observe </dev/null >/dev/console 2>&1 &
  observer_pid=$!
  wait "$npid"
  echo "nos wait status=$?"
  wait "$observer_pid"
else
  observe </dev/null >/dev/console 2>&1 &
fi
exit 0
