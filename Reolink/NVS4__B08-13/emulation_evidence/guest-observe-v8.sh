#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
export LD_LIBRARY_PATH=/lib:/usr/local/lib:/usr/lib:/mnt/app
snapshot() {
 echo "=== $1 ==="
 cat /proc/uptime
 uname -a
 ifconfig -a
 echo "--- processes ---"
 ps
 echo "--- listening ---"
 netstat -lntup || netstat -lntu
 echo "--- tcp ---"
 cat /proc/net/tcp
 echo "--- mounts ---"
 cat /proc/mounts
 echo "--- runtime layout ---"
 ls -ld /mnt/tmp/* /mnt/para/* /dev/ubi* /dev/watchdog /mnt/app/www/index.html
 echo "=== END $1 ==="
}
sleep 9
snapshot early
sleep 17
snapshot normal
sleep 12
snapshot late
sleep 9
echo "=== STOP ==="
sync
poweroff -f
