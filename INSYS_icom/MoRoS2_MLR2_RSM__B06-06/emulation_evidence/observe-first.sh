#!/lab/busybox sh
B=/lab/busybox
sample() {
    echo "=== OBS $1 ==="
    $B cat /proc/uptime
    $B cat /proc/mounts
    $B ip addr show
    $B ip route
    $B ps
    echo "--- NETSTAT $1 ---"
    $B netstat -lntup
    echo "--- END NETSTAT $1 ---"
    echo "=== END OBS $1 ==="
}
$B sleep 10
sample first
$B sleep 16
sample second
$B sleep 18
sample final
$B sleep 10
$B poweroff -f
