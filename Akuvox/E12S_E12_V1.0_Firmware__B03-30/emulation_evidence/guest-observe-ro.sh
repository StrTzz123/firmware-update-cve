#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/app/bin
export LD_LIBRARY_PATH=/app/lib:/lib:/usr/lib
n=0
while [ ! -d /tmp/ipc ] && [ "$n" -lt 15 ]; do sleep 1; n=$((n+1)); done
snapshot() {
    echo "=== $1 ==="
    cat /proc/uptime
    uname -a
    cat /proc/cmdline
    cat /proc/mounts
    ls -l /proc/1/exe
    ifconfig -a
    route -n
    ps
    echo "=== $1 NET BEGIN ==="
    netstat -lntup
    echo "=== $1 NET END ==="
    netstat -lnxp
    echo "=== $1 END ==="
}
sleep 9
snapshot STOCK
echo '[lab] observed group names and numeric IDs'
awk -F: '{print $1,$3}' /etc/group
n=0
while [ "$n" -lt 15 ]; do
    if netstat -lnt | grep -q ':80 ' && ifconfig eth0 | grep -q '10.0.2.15'; then break; fi
    n=$((n+1))
    sleep 1
done
sleep 3
snapshot LAN
echo '=== READY ==='
sleep 17
snapshot FINAL
if [ -f /tmp/lighttpd_error.log ]; then tail -n 20 /tmp/lighttpd_error.log; fi
echo '=== DMESG BEGIN ==='
dmesg
echo '=== DMESG END ==='
echo '=== DONE ==='
