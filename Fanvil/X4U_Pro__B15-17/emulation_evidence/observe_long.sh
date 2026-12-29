#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo
    echo "<<<STATE-$1>>>"
    cat /proc/uptime
    cat /proc/1/comm
    cat /proc/fb
    ls -l /dev/fb*
    ps
    ifconfig -a
    echo "<<<NET-$1>>>"
    netstat -lntup
    echo "<<<ENDNET-$1>>>"
    echo "<<<ENDSTATE-$1>>>"
}
sleep 12
round=0
while [ "$round" -lt 45 ]; do
    if netstat -lnt | grep -q ':80[[:space:]]' && ifconfig eth0 | grep -q '192\.168\.1\.15 '; then
        echo '<<<NATIVE>>>'
        break
    fi
    round=$((round+1))
    sleep 0.25
done
snapshot early
sleep 18
snapshot stock
if [ -e /userdata/log/kernel.log ]; then
    echo '<<<KERNEL-TAIL>>>'
    tail -25 /userdata/log/kernel.log
    echo '<<<END-KERNEL-TAIL>>>'
fi
echo '<<<READY>>>'
sleep 90
snapshot final
sleep 1
echo '<<<END>>>'
