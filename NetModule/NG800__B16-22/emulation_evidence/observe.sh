#!/bin/sh
# Output over a separate QEMU character device, without a remote shell.
sleep 2
if [ -c /dev/vport0p1 ]; then exec >/dev/vport0p1 2>&1; fi
snapshot() {
    echo "=== BEGIN uptime ==="
    cat /proc/uptime
    echo "=== END uptime ==="
    echo "=== BEGIN netstat ==="
    netstat -lntup || netstat -lntu
    netstat -lnxp || netstat -lnx
    echo "=== END netstat ==="
    echo "=== BEGIN interfaces ==="
    ip addr show
    ip route show
    echo "=== END interfaces ==="
    echo "=== BEGIN processes ==="
    ps
    echo "=== END processes ==="
    echo "=== BEGIN logs ==="
    test ! -f /var/log/lighttpd/error.log || tail -30 /var/log/lighttpd/error.log
    echo "=== END logs ==="
    echo "=== SNAPSHOT END ==="
}
snapshot
for delay in 8 10 10 10 10 15 15 20 20 20 20 20 15 15 15 15 15 15 15 15 15 15 15 15 15; do
    sleep "$delay"
    snapshot
done
