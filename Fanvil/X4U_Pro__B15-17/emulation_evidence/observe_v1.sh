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
sleep 22
snapshot early
sleep 18
snapshot stock
if [ -e /userdata/log/kernel.log ]; then
    echo '<<<KERNEL-TAIL>>>'
    tail -25 /userdata/log/kernel.log
    echo '<<<END-KERNEL-TAIL>>>'
fi
echo '<<<READY>>>'
sleep 20
snapshot final
echo '<<<END>>>'
