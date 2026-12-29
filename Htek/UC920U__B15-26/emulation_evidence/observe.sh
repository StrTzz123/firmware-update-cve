#!/bin/sh
echo '=== init ==='
uname -a
cat /proc/cmdline
/bin/busybox --list
/bin/busybox httpd --help
for n in @SLEEPS@; do
  sleep "$n"
  echo "=== snapshot $(cat /proc/uptime) ==="
  readlink /proc/1/exe
  ip -brief address
  echo '=== netstat ==='
  netstat -lntup || netstat -lntu
  echo '=== end netstat ==='
  for i in tcp tcp6 udp udp6; do echo "=== /proc/net/$i ==="; cat /proc/net/$i; done
  echo '=== processes ==='
  echo '=== application state ==='
  for pid in $(pidof voip voip_daemon content.cgi); do
     echo "pid=$pid"
     grep -E '^(Name|State|PPid|Threads):' /proc/$pid/status
     cat /proc/$pid/wchan; echo
  done
  ps -ef || ps
  echo '=== mounts ==='
  cat /proc/mounts
  echo '=== devices ==='
  ls -l /dev/ubi* /dev/fb* /dev/watchdog* /dev/mtd* /hlfs/ /hlfs/rom/ /var/run/
  echo "=== bootlog ==="
  tail -n 36 /var/log/boot
  echo '=== syslog ==='
  tail -n 60 /var/log/messages
  echo '=== snapshot end ==='
done
echo '=== dmesg ==='
dmesg
echo '=== done ==='
