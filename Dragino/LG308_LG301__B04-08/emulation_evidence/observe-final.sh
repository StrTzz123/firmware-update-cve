#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '@@ observer started'
i=0
while [ "$i" -lt 48 ]; do
    sleep 3
    i=$((i+1))
    echo "@@ tick $i"
    cat /proc/uptime
    if [ "$i" -lt 6 ] || [ $((i%3)) -eq 0 ]; then
        echo '@@ netstat'
        netstat -lntup
        echo '@@ end-netstat'
        echo '@@ interfaces'
        ip -4 addr show
        echo '@@ end-interfaces'
    fi
    if [ "$i" -eq 3 ] || [ $((i%5)) -eq 0 ]; then
        echo '@@ status'
        cat /proc/1/comm
        test ! -f /tmp/rcS.last || { echo "rcS last script at uptime"; cat /tmp/rcS.last; }
        grep ubus /proc/net/unix
        ls -ld /var /var/run /var/run/ubus* /tmp /tmp/run /tmp/run/ubus.sock
        ip -s link show dev br-lan
        cat /proc/mounts
        cat /proc/net/ip_tables_names
        cat /proc/modules
        ip route show
        brctl show
        ubus -t 2 call network.interface.lan status
        ps w
        echo '@@ end-status'
        if [ "$i" -ge 10 ]; then
            echo '@@ guest-http'
            wget -T 4 -O - http://10.130.1.1/
            echo "wget rc=$?"
            echo '@@ end-guest-http'
        fi
    fi
    if [ "$i" -eq 10 ] || [ $((i%10)) -eq 0 ] || [ "$i" -eq 5 ]; then
        echo '@@ logread'
        logread
        echo '@@ end-logread'
    fi
done
echo '@@ done'
