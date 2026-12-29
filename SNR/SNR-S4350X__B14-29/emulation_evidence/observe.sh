#!/bin/sh
export PATH=/usr/local/sbin:/usr/local/bin:/sbin:/usr/sbin:/bin:/usr/bin
export SYSTEMD_PAGER=cat SYSTEMD_COLORS=0
if [ -c /dev/ttyAMA1 ]; then
    stty -F /dev/ttyAMA1 raw -echo
    exec >/dev/ttyAMA1 2>&1
else
    exec >/dev/console 2>&1
fi
echo "=== B14-29 guest observer ==="
uname -a
cat /etc/os-release
snapshot() {
    echo "=== GUEST SNAPSHOT $1 ==="
    cat /proc/uptime
    ifconfig -a
    echo "=== netstat -lntup ==="
    netstat -lntup || netstat -lntu
    echo "=== end netstat ==="
    for f in tcp tcp6 udp udp6; do
        echo "/proc/net/$f"
        cat /proc/net/"$f"
    done
    echo '=== guest wget GET / ==='
    wget -S -T 3 -O - http://127.0.0.1:80/ 2>&1
    echo "wget exit=$?"
    echo "=== status ==="
    systemctl --no-pager --no-legend list-units --type=service --state=running,failed
    systemctl is-active multi-user.target
    ls -l /dev/mtdblock3 /dev/mmcblk0p1 /nos /webs/index.html
    cat /proc/mtd
    echo "=== END SNAPSHOT $1 ==="
}
sleep 4
snapshot early
if [ ! -f /b14-lab ]; then exit 0; fi
sleep 26
snapshot middle
sleep 47
snapshot late
echo '=== processes ==='
ps -w
echo '=== modules ==='
cat /proc/modules
echo '=== journal ==='
journalctl -b --no-pager -u dcn.service -u netconfd.service -u telemetry.service -u nos.service -n 70
echo '=== kernel tail ==='
dmesg | tail -100
echo '=== DONE ==='
