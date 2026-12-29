#!/bin/sh
snapshot() {
    echo ">>> SNAP $1"
    cat /proc/uptime
    uname -a
    ps
    ls -ld /www /tmp/app /tmp/app/current_config
    ls -la /www
    cat /tmp/Mount_Check.txt
    cat /proc/modules
    echo ">>> LINKS $1"
    ifconfig -a
    echo "<<< LINKS $1"
    echo ">>> NETSTAT $1"
    netstat -lntu
    echo "<<< NETSTAT $1"
    cat /proc/net/tcp /proc/net/udp
    echo "<<< SNAP $1"
}
sleep 12
snapshot early
sleep 23
snapshot late
