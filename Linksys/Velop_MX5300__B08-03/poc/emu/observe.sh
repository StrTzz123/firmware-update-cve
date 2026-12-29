#!/bin/sh
# Read-only guest snapshots (every 15 s) -> lab.diag
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
snapshot() {
    echo '=== SNAPSHOT ==='
    cat /proc/uptime
    echo '=== NETSTAT ==='
    netstat -lntup 2>/dev/null || netstat -lntu
    echo '=== END NETSTAT ==='
    ip addr show
    echo '=== PROCESS ==='
    ps
    echo '=== STATE ==='
    ls -l /etc/lighttpd.conf /tmp/lighttpd.conf /var/run/lighttpd.pid 2>&1
    if pgrep -x syseventd >/dev/null; then
        for key in system-status lan-status httpd-status jnap-status; do
            echo "$key=$(sysevent get "$key")"
        done
    fi
    echo '=== END SNAPSHOT ==='
}
i=0
while [ "$i" -lt 40 ]; do
    snapshot
    i=$((i+1))
    sleep 15
done
