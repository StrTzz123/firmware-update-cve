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
    $B netstat -lntu
    echo "--- END NETSTAT $1 ---"
    echo "--- SOCKETS $1 ---"
    for tab in tcp tcp6 udp udp6; do echo "$tab"; $B cat /proc/net/$tab; done
    for d in /proc/[0-9]*/fd; do
        proc=${d%/fd}
        name=$($B cat "$proc/comm" 2>/dev/null)
        $B ls -l "$d" 2>/dev/null | $B awk -v title="$proc $name" '/socket:\[/{ print title, $NF }'
    done
    echo "--- END SOCKETS $1 ---"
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
