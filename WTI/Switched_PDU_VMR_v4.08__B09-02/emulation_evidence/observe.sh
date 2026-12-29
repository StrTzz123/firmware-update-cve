#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
snapshot(){
    echo "===STATE $1==="
    cat /proc/uptime
    cat /proc/1/comm
    /bin/busybox ps
    /bin/busybox ifconfig -a
    echo "===NET $1==="
    /bin/netstat -lntup || /bin/busybox netstat -lntu
    echo "===ENDNET $1==="
    cat /proc/net/tcp /proc/net/tcp6
    echo "===ENDSTATE $1==="
}
sleep 5
snapshot early
sleep 25
snapshot sysv
sleep 5
if ! grep -Eqi ':[0]*50[[:space:]]+[^ ]+[[:space:]]+0A ' /proc/net/tcp /proc/net/tcp6; then
    echo '[lab] checking firmware Apache configuration and running vendor webs script'
    /bin/lt-httpd -t
    /etc/init.d/webs
    sleep 3
    snapshot webs
    if ! grep -Eqi ':[0]*50[[:space:]]+[^ ]+[[:space:]]+0A ' /proc/net/tcp /proc/net/tcp6; then
        echo '[lab] no TCP/80 yet, supply missing Listen with -C'
        /bin/lt-httpd -C 'Listen 80' -C 'ServerName 192.168.76.10'
    fi
fi
sleep 5
snapshot final
sleep 6
echo '===APACHELOG==='
tail -n 20 /var/log/apache/error_log /var/log/apache/access_log
echo '===ENDAPACHELOG==='
echo '===DONE==='
