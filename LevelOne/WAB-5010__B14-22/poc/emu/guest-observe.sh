#!/bin/sh
# /lab/observe: runs on ttyS1 (host <- unix socket). Started through a copy of busybox named "ash" so that its
# comm matches the "*ash*" exemption of lib/upgrade/common.sh:kill_remaining() and it survives the upgrade sweep.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
exec </dev/ttyS1 >/dev/ttyS1 2>&1
echo "=== lab observer start: pid $$ comm $(cat /proc/$$/comm 2>/dev/null) ==="
uname -a
echo "cmdline: $(cat /proc/cmdline)"
insmod /lab/mii.ko 2>&1; insmod /lab/pcnet32.ko 2>&1
# Emulator adaptation: the Malta kernel reports no "CUS227" machine string; lib/ar71xx.sh:224 maps it to cus227.
mkdir -p /tmp/sysinfo; echo cus227 > /tmp/sysinfo/board_name
ip link set lo up 2>&1
ip link set eth0 up 2>&1; ip addr add 192.168.188.253/24 dev eth0 2>&1
# the vendor network start removes the address again -> keep the lab address in place
( while :; do ip addr show eth0 | grep -q 192.168.188.253 || ip addr add 192.168.188.253/24 dev eth0; ip link set eth0 up; sleep 3; done ) &
echo '@@READY'
while IFS= read -r line; do
  [ "$line" = "bye" ] && break
  echo "@@BEGIN $line"
  eval "$line" </dev/null
  echo "@@END $?"
done
echo '@@OBS_EXIT'
