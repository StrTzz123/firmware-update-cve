#!/bin/ash
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
B=/bin/busybox
snapshot() {
 echo "=== SNAP $1 ==="
 $B cat /proc/uptime
 $B cat /proc/1/comm
 $B ps
 $B ifconfig -a
 echo "=== NETSTAT $1 ==="
 /bin/netstat -lntup
 echo "=== ENDNET $1 ==="
 if [ -f /var/log/apache/error_log ]; then $B tail -n 20 /var/log/apache/error_log; fi
 echo "=== END $1 ==="
}
$B sleep 6
snapshot early
$B sleep 18
snapshot sysv
$B sleep 16
snapshot late
$B sleep 6
echo "=== DONE ==="
