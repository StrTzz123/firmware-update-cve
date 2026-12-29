#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "LAB-OBSERVE"
uname -a
cat /proc/cmdline
for rounds in 1 2 3 4 5 6 7 8 9 10 11 12; do
  sleep 9
  echo "=== SAMPLE $rounds ==="
  cat /proc/uptime
  readlink /proc/1/exe
  runlevel
  ip -4 addr show
  date -u
  echo '=== NETSTAT ==='
  netstat -lntu
  echo '=== END NETSTAT ==='
  case "$rounds" in
    1|3|5|7|9|11|12)
      cat /proc/mounts
      cat /run/data-partition-state
      echo "=== VERSION FILE ==="
      cat /run/versions
      echo "=== END VERSION FILE ==="
      ps w
      if [ "$rounds" -ge 3 ]; then
        echo "=== SOCKET OWNERS ==="
        python3 -B /data/lab-listeners.py
        echo "=== END SOCKET OWNERS ==="
      fi
      svstat /service/*
      # Later services can appear during the /proc walk. Capture a second netstat snapshot.
      echo '=== NETSTAT ==='
      netstat -lntu
      echo '=== END NETSTAT ==='
      ls -l /var/run/php* /run/www /var/volatile/log/hiawatha
      for l in /var/log/gui/current /var/log/venus-platform/current /var/volatile/log/hiawatha/{system,error}.log /var/log/messages /var/log/php-fpm.log; do
        if [ -f "$l" ]; then echo "=== $l ==="; tail -20 "$l"; fi
      done
    ;;
  esac
  echo "=== END SAMPLE $rounds ==="
done
