#!/bin/sh
# Read-only state sampler on the second serial port (ttyS1) of the emulated gateway.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '@@ observer started'
i=0
while [ "$i" -lt 150 ]; do
    sleep 2
    i=$((i+1))
    echo "@@ tick $i uptime $(cut -d' ' -f1 /proc/uptime)"
    echo '@@ status'
    echo "pid1: $(cat /proc/1/comm)"
    echo '--- /etc/shadow (live) ---'
    head -2 /etc/shadow
    echo '--- listening ---'
    netstat -lntp 2>/dev/null | grep -E ':(22|80) '
    echo '--- processes ---'
    ps w | grep -E 'uhttpd|dropbear|haserl' | grep -v grep
    echo '@@ end-status'
done
echo '@@ done'
