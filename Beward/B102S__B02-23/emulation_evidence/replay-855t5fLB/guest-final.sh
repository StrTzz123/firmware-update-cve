#!/lab/busybox sh
# Only runs inside the ARM guest.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/lab/bin
b=/lab/busybox
$b mount -t devtmpfs devtmpfs /dev
$b mount -t proc proc /proc
$b mount -t sysfs sysfs /sys
exec </dev/console >/dev/console 2>&1
$b --install -s /lab/bin
ulimit -c 0
echo '=== LAB: kernel + modules ==='
$b uname -a
for m in virtio_mmio failover net_failover virtio_net virtio_console; do
    $b insmod /lab/$m.ko
done
$b ip link set lo up
$b ip link set eth0 up
$b ip addr add 192.168.0.99/24 dev eth0
$b ip addr show
echo '=== LAB: PID 1 ==='
$b readlink /proc/1/exe
$b cat /proc/1/comm
echo '=== LAB: supplied BusyBox ===' 
/bin/busybox sh -c 'echo "firmware shell OK"; /bin/busybox | /lab/busybox head -n 2'
echo "busybox shell rc=$?"
echo '=== LAB: mount volatile config and use guest PL031 RTC ==='
$b mount -t tmpfs -o size=16m tmpfs /config
$b mkdir -p /config/onvif /config/param /syslog /dev/misc /var/lock /var/tmp
$b ln -s /dev/rtc0 /dev/misc/hi_rtc
$b ln -s /dev/rtc0 /dev/misc/hc_rtc
$b ls -l /dev/rtc0 /dev/misc/*rtc
sockets() {
    $b netstat -lntue
    for proto in tcp tcp6 udp udp6; do
        echo ">>> /proc/net/$proto"
        $b cat "/proc/net/$proto"
    done
    for p in /proc/[0-9]*; do
        case "$($b readlink "$p/exe")" in */ix3000|*/device_service|*/miniupnpd) ;; *) continue;; esac
        for f in "$p"/fd/*; do
            dest=$($b readlink "$f")
            case "$dest" in socket:*) echo "$p $($b cat "$p/comm") $dest";; esac
        done
    done
}
echo '=== LAB: unmodified /etc/init.d/rcS with supplemental /usr/run ==='
/etc/init.d/rcS
echo "rcS rc=$?"
$b sleep 2
echo '=== LAB: after rcS ==='
$b ps -o pid,ppid,stat,args | $b grep -v '\['
$b netstat -lntue
echo '=== LAB: waiting for guest HTTP ==='
for i in $($b seq 1 48); do
    if $b netstat -lnt | $b grep -q ':80 .*LISTEN'; then break; fi
    $b sleep 1
done
$b sleep 5
$b ip addr show
$b ip route show
$b cat /proc/uptime
$b ps -o pid,ppid,stat,args | $b grep -v '\['
echo '=== LAB: netstat begin ==='
sockets
echo '=== LAB: netstat end ==='
echo '=== LAB: HTTP window ==='
$b sleep 24
echo '=== LAB: netstat final ==='
sockets
echo '=== LAB: last ps ==='
$b ps -o pid,ppid,stat,args | $b grep -v '\['
$b cat /proc/uptime
echo '=== LAB: end ==='
$b poweroff -f
$b sleep 30
