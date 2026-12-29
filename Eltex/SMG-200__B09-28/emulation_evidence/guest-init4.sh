#!/bin/sh
export PATH=/sbin:/usr/sbin:/bin:/usr/bin
echo "[lab] prepare eMMC aliases for rc.emmc on virtio"
ls -l /dev/vd* /dev/hvc*
if [ -b /dev/vda4 ]; then
    ln -s /dev/vda /dev/mmcblk0
    for n in 1 2 3 4; do ln -s /dev/vda$n /dev/mmcblk0p$n; done
fi
observe() {
    index=0
    for delay in 5 10 14 12 14 18 20; do
        index=$((index+1))
        sleep "$delay"
        echo '--- SNAPSHOT ---'
        cat /proc/uptime
        date
        cat /proc/mounts
        echo '--- IP ---'
        ifconfig -a
        route -n
        echo '--- NETSTAT ---'
        netstat -lntup || netstat -lntu
        echo '--- SS ---'
        ss -lntup
        echo '--- PS ---'
        ps
        echo '--- FILES ---'
        ls -ld /tmp/fs/install /tmp/fs_upd/install /usr/bin/smg/webspp /home/web /tmp/logs/*
        echo '--- DIAGNOSTICS ---'
        cat /proc/net/arp
        if [ "$index" -ge 3 ]; then
            ss -nt
            if [ "$index" = 3 ]; then
                echo '--- LAB HTTP ---'
                # This script runs only in the throwaway guest. Keep normal INPUT/OUTPUT processing.
                iptables -nvL SRV_IN
                iptables -nvL SRV_OUT
                if [ -b /dev/vda4 ] && [ -c /dev/hvc0 ] && [ "$(cat /sys/class/net/eth0/address)" = 52:54:00:09:28:01 ]; then
                    iptables -I SRV_OUT 1 -o eth0 -s 192.168.1.2/32 -d 192.168.1.1/32 -p tcp --sport 80 -j RETURN
                    echo "lab HTTP reply rule exit=$?"
                    iptables -I SRV_IN 1 -i eth0 -s 192.168.1.1/32 -d 192.168.1.2/32 -p tcp --dport 80 -j RETURN
                    echo "lab HTTP request rule exit=$?"
                fi
                echo '--- END LAB HTTP ---'
            fi
            echo '--- NETWORK COUNTERS ---'
            ip -s link show eth0
            cat /proc/net/snmp | head -2
            iptables -nvL
            echo '--- END COUNTERS ---'
            echo '--- APP ---'
            latest=$(ls -t /tmp/logs/app_log_*.log | head -2 | tail -1)
            [ -n "$latest" ] && tail -25 "$latest"
            echo '--- END APP ---'
            if [ "$index" = 3 ] || [ "$index" = 5 ]; then
                echo '--- LOCAL GET ---'
                for host in 127.0.0.1 192.168.1.2; do
                    echo "GET http://$host/"
                    /usr/bin/curl -q -sS -i -m 5 -H 'Host: 192.168.1.2' -H 'Connection: close' "http://$host/"
                    echo "curl_exit=$?"
                done
                if [ "$index" = 3 ]; then
                    echo 'GET http://192.168.1.2/login'
                    /usr/bin/curl -q -sS -i -m 6 -H 'Connection: close' http://192.168.1.2/login
                    echo "curl_exit=$?"
                fi
                echo '--- END GET ---'
            fi
        fi
        echo '--- END ---'
    done
}
if [ -c /dev/hvc0 ]; then
    observe </dev/null >/dev/hvc0 2>&1 &
else
    observe </dev/null >/dev/console 2>&1 &
fi
echo "[lab] exec /sbin/init"
exec /sbin/init
