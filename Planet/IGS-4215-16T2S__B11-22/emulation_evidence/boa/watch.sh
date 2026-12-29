#!/bin/sh
/lab/util sleep 7
echo '=== B11-22 after rc ==='
uname -a
cat /proc/mounts
cat /proc/modules
ifconfig -a
netstat -lntu
echo '=== launching /bin/boa -c /etc -d ==='
echo 7 > /proc/sys/kernel/printk
cd /
/bin/boa -c /etc -d &
B=$!
echo "boa pid=$B"
/lab/util sleep 7
if test -d "/proc/$B"; then
  cat /proc/$B/status
  cat /proc/$B/wchan
else
  wait $B
  echo "boa exit=$?"
fi
ls -la /var/run
ps
echo '=== BEGIN NETSTAT ==='
netstat -lntu
cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
echo '=== END NETSTAT ==='
for i in /proc/[0-9]*/comm; do
  case "$(cat $i)" in
     boa|inetd|polld|swctrl|initd)
       echo "$i"; cat $i
       ls -l "${i%/comm}/fd/" 2>/dev/null
       cat "${i%/comm}/wchan"
       echo
       ;;
  esac
done
echo '=== RC READY ==='
