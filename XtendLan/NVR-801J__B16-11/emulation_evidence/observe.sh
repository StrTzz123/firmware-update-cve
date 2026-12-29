#!/bin/sh
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
mkdir /lab/trace
if mount -t tracefs tracefs /lab/trace; then
  cd /lab/trace
  for event in sched/sched_process_exec sched/sched_process_exit signal/signal_deliver syscalls/sys_enter_exit syscalls/sys_enter_exit_group; do
    if [ -e "events/$event/filter" ]; then
      echo 'common_comm == "Sofia"' > "events/$event/filter" && echo 1 >"events/$event/enable"
      echo "LAB event $event rc=$?"
    fi
  done
  cd /
fi
for i in 1 2 3; do
  case "$i" in
    1) sleep 27 ;;
    2) sleep 39 ;;
    3) sleep 55 ;;
  esac
  echo
  echo "LAB_DIAG_BEGIN $i"
  cat /proc/uptime
  echo '--- ps ---'
  ps
  echo '--- Sofia lifecycle ---'
  cat /lab/trace/trace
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
