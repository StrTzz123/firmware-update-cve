#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo
    echo "<<<STATE-$1>>>"
    cat /proc/uptime
    cat /proc/1/comm
    ps
    ifconfig -a
    cat /proc/mounts
    echo "<<<NET-$1>>>"
    netstat -lntup
    echo "<<<ENDNET-$1>>>"
    echo "<<<ENDSTATE-$1>>>"
}
sleep 28
snapshot stock
if ! ifconfig eth0 | grep -q '192\.168\.1\.179'; then
    echo '[lab] restoring test IP on eth0'
    ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up
fi
ifconfig lo up
if netstat -lnt | grep -q ':80[[:space:]]'; then
    echo '[lab] TCP port 80 already in use, leaving it unchanged'
else
    echo '[lab] manual start: /usr/sbin/httpd -f -p 80 -h /webroot'
    . /etc/profile
    /usr/sbin/httpd -f -p 80 -h /webroot &
fi
sleep 3
snapshot web
echo '<<<READY>>>'
sleep 14
snapshot final
echo '<<<END>>>'
