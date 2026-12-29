#!/bin/sh
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
for i in 1 2; do
  if [ "$i" = 1 ]; then sleep 14; else sleep 19; fi
  echo
  echo "LAB_DIAG_BEGIN $i"
  cat /proc/uptime
  echo '--- ps ---'
  ps
  echo '--- mounts and modules ---'
  cat /proc/mounts /proc/modules
  echo '--- ifconfig -a ---'
  ifconfig -a
  echo '--- firmware paths ---'
  ls -l /var/Sofia /usr/bin/Sofia.tar.lzma /mnt/web/index.htm /mnt/web/Login.htm /mnt/web/DVR.htm /dev/mmz_userdev /dev/watchdog /dev/fb0
  echo "LAB_DIAG_END $i"
  echo "LAB_NET_BEGIN $i"
  cat /proc/uptime
  echo '--- netstat -lntup ---'
  netstat -lntup || netstat -an
  for proto in tcp tcp6 udp udp6; do
    echo "--- /proc/net/$proto ---"
    cat /proc/net/$proto
  done
  echo "LAB_NET_END $i"
done
echo 'LAB_DONE'
