#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '=== LAB: vendor rcS returned ==='
sleep 3
ifconfig -a
ls -l /var/boa.conf /var/run/webs.pid /dev/mtdblock0
grep -E '^(Port|DocumentRoot|DirectoryIndex)' /var/boa.conf
echo '=== LAB: snapshot after rcS ==='
/lab/gueststat
echo '=== LAB: configure emulated LAN ==='
ifconfig lo 127.0.0.1 up
if [ -d /sys/class/net/br0 ]; then
    ifconfig br0 192.168.0.1 netmask 255.255.255.0 up
    ifconfig eth0 0.0.0.0 up
    brctl addif br0 eth0
else
    ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
fi
sleep 2
echo '=== GUEST_NET_BEGIN ==='
ifconfig -a
route -n
/bin/busybox netstat -lntup
/lab/gueststat
echo '=== GUEST_NET_END ==='
echo yes > /lab/done
echo '=== LAB: ready for GET ==='
