#!/bin/sh
# Guest, once before rc.sysinit. Only the background sampler continues.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
(
  i=0
  until [ -c /dev/ttyPS1 ]; do
    sleep 1
    i=$((i+1))
    [ "$i" -lt 60 ] || exit 2
  done
  exec >/dev/ttyPS1 2>&1
  echo '@@OBSERVING'
  uname -a
  cat /proc/cmdline
  cat /proc/mounts
  i=0
  while [ "$i" -lt 36 ]; do
    echo "@@TIME $i"
    cat /proc/uptime
    [ ! -e /var/run/sysinit.done ] || echo '@@SYSINIT_DONE'
    echo '@@IFACE'
    ip addr show
    ip route show
    echo '@@END'
    echo '@@NETSTAT'
    netstat -lntup || netstat -lntu
    echo '@@END'
    if [ $((i%3)) -eq 0 ]; then
      echo '@@INIT'
      cat /var/log/init.log
      echo '@@END'
      echo '@@PROC'
      ps -o pid,ppid,stat,comm
      echo '@@END'
      echo '@@WEBLOG'
      ls -l /tmp/apache2/logs /var/log/httpd /service/httpd/logs
      for log in /tmp/apache2/logs/error_log /var/log/httpd/current /service/httpd/logs/error_log; do
        if [ -f "$log" ]; then tail -n 20 "$log"; fi
      done
      echo '@@END'
    fi
    if [ $((i%6)) -eq 0 ]; then
      echo '@@DMESG'
      dmesg
      echo '@@END'
    fi
    echo "@@SAMPLED $i"
    i=$((i+1))
    sleep 5
  done
) </b05-observe.sh &
exit 0
