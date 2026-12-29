#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo '@@OBSERVER'
sleep 4
for mod in mii pcnet32; do
    /lab/busd --insmod /lab/$mod.ko
    echo "$mod insmod rc=$?"
done
echo '@@MODULES'
cat /proc/modules
echo '@@EARLY'
ifconfig -a
ps
i=0
while [ "$i" -lt 24 ]; do
    sleep 2
    i=$((i+1))
    printf 'tick %s pid1=' "$i"
    cat /proc/1/comm
    if [ -f /tmp/sys_booting ]; then echo 'sys_booting present'; else echo 'sys_booting absent'; fi
    if [ "$i" -ge 6 ] && [ ! -e /tmp/sys_booting ] && pidof uhttpd >/dev/null; then break; fi
    if [ "$i" = 10 ]; then ps; fi
done
echo '@@BEFORE_LAN'
cat /proc/uptime
ifconfig -a
netstat -lntu
echo '@@LAN'
if [ -d /sys/class/net/br-lan/bridge ] && ifconfig br-lan | grep -q '192.168.1.1'; then
    echo "attaching PCnet eth0 to br-lan"
    ifconfig eth0 up
    brctl addif br-lan eth0
else
    echo "setting PCnet eth0 to 192.168.1.1/24"
    ifconfig eth0 192.168.1.1 netmask 255.255.255.0 up
fi
sleep 3
echo '@@IFCONFIG'
ifconfig -a
echo '@@ROUTE'
cat /proc/net/route
echo '@@PS'
ps
echo '@@NETSTAT'
netstat -lntup || netstat -lntu
echo '@@SOCKETS'
for f in tcp tcp6 udp udp6; do echo "/proc/net/$f"; cat "/proc/net/$f"; done
echo '@@STATE'
cat /proc/1/comm
cat /proc/uptime
ls -l /tmp/sys_booting /dev/mtdblock6 /proc/mtd /dev/watchdog
ls -ld /www /www/index.html /www/cgi-bin/luci
cat /proc/mounts
echo '@@CURL'
sleep 12
echo '@@AFTER'
ps
netstat -lntup || netstat -lntu
echo '@@SYSLOG'
cat /var/log/messages
echo '@@DMESG'
dmesg
echo '@@DONE'
