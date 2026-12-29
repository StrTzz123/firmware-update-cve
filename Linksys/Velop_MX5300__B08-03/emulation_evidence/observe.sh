#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo '=== SNAPSHOT ==='
    cat /proc/uptime
    echo '=== NETSTAT ==='
    netstat -lntup || netstat -lntu
    echo '=== END NETSTAT ==='
    ip addr show
    ip route
    echo '=== PROCESS ==='
    ps
    echo '=== STATE ==='
    ls -l /etc/lighttpd.conf /tmp/lighttpd.conf /var/run/lighttpd.pid
    if [ -e /tmp/lighttpd.conf ]; then
        grep -E 'server.bind|server.port|SERVER\["socket"\]' /tmp/lighttpd.conf
    fi
    if pgrep -x syseventd >/dev/null; then
        for key in system-status lan-status httpd-status jnap-status; do
            echo "$key=$(sysevent get "$key")"
        done
    fi
    echo '=== END SNAPSHOT ==='
}
sleep 4
i=0
while [ "$i" -lt 36 ]; do
   snapshot
   i=$((i+1))
   sleep 5
done
