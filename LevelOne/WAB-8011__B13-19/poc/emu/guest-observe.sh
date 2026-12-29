#!/bin/sh
# /lab/observe: runs on ttyS1 (host <- unix socket). Executed through /lab/ash so that its
# comm ("labash") matches the "*ash*" exemption of lib/upgrade/common.sh:kill_remaining() and the
# console keeps logging while the vendor upgrade script sweeps processes.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
exec </dev/ttyS1 >/dev/ttyS1 2>&1
echo "=== lab observer start: pid $$ comm $(cat /proc/$$/comm 2>/dev/null) ==="
uname -a
echo "cmdline: $(cat /proc/cmdline)"
insmod /lab/mii.ko 2>&1; insmod /lab/pcnet32.ko 2>&1
n=0
while [ "$n" -lt 110 ] && [ ! -e /tmp/lab-rc-finished ]; do sleep 1; n=$((n+1)); done
echo "=== rcS finished marker after ${n}s: $(cat /tmp/lab-rc-finished 2>/dev/null) ==="
# Target hardware identity: the real board is an AP152 (cpuinfo "machine" = "*AP152 reference board",
# lib/ar71xx.sh:202). The Malta kernel has no such string, so the vendor detection would report "unknown".
mkdir -p /tmp/sysinfo; echo ap152 > /tmp/sysinfo/board_name
echo "cpuinfo machine: '$(awk 'BEGIN{FS=":"} /machine/ {print $2}' /proc/cpuinfo)' -> /tmp/sysinfo/board_name set to: $(cat /tmp/sysinfo/board_name)"
ip link set eth0 up 2>&1; ip addr add 10.0.2.15/24 dev eth0 2>&1
sleep 2
echo '@@READY'
while IFS= read -r line; do
  [ "$line" = "bye" ] && break
  echo "@@BEGIN $line"
  eval "$line" </dev/null
  echo "@@END $?"
done
echo '@@OBS_EXIT'
