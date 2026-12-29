#!/bin/sh
# Guest-side lab helper (runs from the initramfs, not part of the firmware).
#  b10mode=mac    : supply the board MAC data (/dev/mtdblock5) ~18 s after boot, as on a real
#                   board -> vendor S98configinit takes its normal branch (configserver,
#                   systemconf, lighttpd, telnetd).
#  b10mode=nomac  : supply nothing -> S98configinit stays in its invalid-MAC branch.
# The helper then gives eth0 the firmware's default LAN address so that the host-side
# port forwards work and prints PROBE_NOW once the service under test is listening.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mode=mac
case " $(cat /proc/cmdline) " in *" b10mode=nomac "*) mode=nomac;; esac
echo "[lab] observer started mode=$mode uptime=$(cat /proc/uptime)"
sleep 3
uname -a
cat /proc/cmdline
echo '[lab] load Malta PCnet drivers'
insmod /lab/mii.ko
insmod /lab/pcnet32.ko
sleep 10
if [ "$mode" = mac ]; then
  echo '[lab] board data for the virtual NIC in guest tmpfs (/dev/mtdblock5)'
  [ -e /dev/mtdblock5 ] || cp /lab/board-mac.bin /dev/mtdblock5
  ls -l /dev/mtdblock5
  /usr/sbin/macmanage get
  echo "[lab] macmanage rc=$?"
fi
want=':80 '
[ "$mode" = nomac ] && want=':23 '
i=0
while [ $i -lt 60 ]; do
  netstat -lnt 2>/dev/null | grep -q "$want" && break
  sleep 2
  i=`expr $i + 1`
done
echo "[lab] waited $i polls for '$want', uptime=$(cat /proc/uptime)"
echo '--- PS ---'
ps w
echo '--- NETSTAT ---'
netstat -lntup 2>/dev/null || netstat -lnt
echo '--- macaddr.conf ---'
cat /var/macaddr.conf 2>/dev/null
echo '--- interfaces ---'
ifconfig -a
if ! ifconfig -a | grep -q '192.168.188.253'; then
  echo '[lab] assigning lab eth0 192.168.188.253/24'
  ifconfig eth0 192.168.188.253 netmask 255.255.255.0 up
fi
ifconfig lo 127.0.0.1 up
sleep 3
echo '[lab] PROBE_NOW'
