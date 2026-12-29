#!/bin/sh
sleep 6
echo '=== ORIGINAL_INIT_SNAPSHOT ==='
cat /proc/uptime
cat /proc/1/status
/bin/ps
cat /proc/mounts
cat /proc/modules
ls -l /home /home/hik /home/app
ls -l /proc/hkvs/ability /dev/mtdblock1 /dev/hikded /home/start.sh
if [ -f /etc/rcS.d/S90start_cramfs ] && [ ! -e /proc/hkvs/ability ] && [ ! -e /home/start.sh ]; then
    echo '=== second attempt: original S90start_cramfs with BOOTMODE=cramfs, expanded CramFS in /home/hik ==='
    BOOTMODE=cramfs /bin/sh -x /etc/rcS.d/S90start_cramfs
    echo "S90start_cramfs shell rc=$?"
fi
sleep 4
echo '=== AFTER_STARTUP ==='
ls -l /home/start.sh /home/app /dev/hikded /proc/hkvs
cat /proc/uptime
/bin/ps
/sbin/ifconfig -a
echo '=== BEGIN_NETSTAT ==='
echo '+ /bin/netstat -lntu'
/bin/netstat -lntu
echo "netstat rc=$?"
echo '+ /bin/netstat -an'
/bin/netstat -an
for f in /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6; do
    echo "+ cat $f"
    cat "$f"
done
echo '=== END_NETSTAT ==='
sleep 12
echo '=== FINAL_SNAPSHOT ==='
cat /proc/uptime
/bin/ps
/bin/netstat -an
echo '=== DONE_B10_09 ==='
