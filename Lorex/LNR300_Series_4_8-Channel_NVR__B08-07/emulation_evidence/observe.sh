#!/bin/sh
export PATH=/bin:/sbin
for step in 5 8 12 15; do
  sleep "$step"
  echo "=== SAMPLE $step ==="
  cat /proc/uptime
  ifconfig -a
  ps
  echo "=== LISTEN $step ==="
  netstat -lntup || netstat -an
  echo "=== END LISTEN $step ==="
  for f in tcp tcp6 udp udp6; do echo /proc/net/$f; cat /proc/net/$f; done
  for f in /proc/[0-9]*/comm; do
    n=$(cat "$f" 2>/dev/null)
    case "$n" in hicore|iscsid|pppoed|tunnelStart|inetd) p=${f%/comm}; echo "$p $n"; cat "$p"/wchan; echo; ls -l "$p"/fd | grep -E 'socket|/dev/' ;; esac
  done
  if [ "$step" = 8 ]; then
    cat /proc/mounts
    ls -l /home/app/ /home/app/webs/ /dev/hikio /dev/cmem /dev/ti81xx_mcasp /dev/mtdblock1
    cat /proc/devices
  fi
  echo "=== END SAMPLE $step ==="
done
echo '[lab] observations complete'

