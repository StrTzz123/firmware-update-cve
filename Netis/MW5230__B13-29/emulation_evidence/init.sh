#!/lab/busybox sh
B=/lab/busybox
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
export HOME=/ TERM=vt100
$B mount -t proc proc /proc
$B mount -t devtmpfs devtmpfs /dev
$B mkdir -p /var/tmp /var/sys /var/run /var/log /dev/pts
$B mount -t sysfs sysfs /var/sys
$B mount -t devpts devpts /dev/pts
$B insmod /lab/mii.ko
$B insmod /lab/pcnet32.ko
$B ifconfig lo 127.0.0.1 up
mode=$($B cat /lab/mode)
if [ "$mode" = bridged ]; then
    for mod in llc stp bridge dummy x_tables xt_tcpudp ip_tables iptable_filter iptable_mangle; do
        $B insmod /lab/$mod.ko
    done
    $B ip link set dummy0 name eth1
    $B ifconfig eth0 192.168.1.1 netmask 255.255.255.0 up
else
    $B ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
fi
echo "=== B13 start $mode ==="
$B uname -a
$B ifconfig -a
$B cat /proc/modules
snap() {
    echo "=== B13 $1 ps ==="
    $B cat /proc/uptime
    $B ps
    echo "=== B13 $1 netstat ==="
    if [ "$mode" = web ]; then
        $B netstat -lntup
    else
        $B netstat -lntu
    fi
    echo "=== B13 $1 end ==="
    if [ "$mode" = verified ] || [ "$mode" = factory ]; then
        $B cat /proc/net/tcp
        for n in $($B pidof boa); do
            echo "=== B13 boa pid=$n sockets ==="
            $B ls -l /proc/$n/fd/ | $B grep 'socket:'
        done
    fi
    if [ "$mode" = bridged ]; then
        echo "=== B13 $1 bridge ==="
        /bin/brctl show
        $B cat /proc/net/tcp /proc/net/udp
        for proc in /proc/[0-9]*; do
            sockets=$($B ls -l "$proc/fd" 2>/dev/null | $B grep 'socket:')
            if [ -n "$sockets" ]; then
                echo "=== B13 owner $proc $($B cat "$proc/comm") ==="
                echo "$sockets"
            fi
        done
    fi
    $B ifconfig -a
}
observe() {
    $B sleep 6
    snap early
    if [ "$mode" = bridged ]; then $B sleep 26; else $B sleep 12; fi
    snap ready
    if [ "$mode" = bridged ]; then $B sleep 18; else $B sleep 10; fi
    snap last
    echo '=== B13 done ==='
}
if [ "$mode" = native ]; then
    observe </dev/null >/dev/console 2>&1 &
    echo '=== B13 exec /sbin/init ==='
    exec /sbin/init
fi
if [ "$mode" = web ] || [ "$mode" = verified ]; then
    $B ln -s /web /var/web
    echo '=== B13 starting vendor Boa with arguments from /bin/webs ==='
    /bin/boa -p /web -f /etc/boa.conf &
    observe
    exec $B sleep 90
fi
if [ "$mode" = factory ] || [ "$mode" = bridged ]; then
    echo '=== B13 guest RAM only: blank flash file, firmware factory initialization ==='
    $B dd if=/dev/zero of=/dev/mtd bs=1M count=16
    /bin/flash default
    echo "=== B13 flash default rc=$? ==="
    observe </dev/null >/dev/console 2>&1 &
    echo '=== B13 exec /sbin/init ==='
    exec /sbin/init
fi
