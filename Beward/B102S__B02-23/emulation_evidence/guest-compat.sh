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
for m in virtio_mmio failover net_failover virtio_net; do
    $b insmod /lab/$m.ko
done
$b ip link set lo up
$b ip link set eth0 up
$b ip addr add 192.168.0.1/24 dev eth0
$b ip addr show
echo '=== LAB: PID 1 ==='
$b readlink /proc/1/exe
$b cat /proc/1/comm
echo '=== LAB: supplied BusyBox ===' 
/bin/busybox sh -c 'echo "firmware shell OK"; /bin/busybox | /lab/busybox head -n 2'
echo "busybox shell rc=$?"
echo '=== LAB: unmodified /etc/init.d/rcS ==='
/etc/init.d/rcS
echo "rcS rc=$?"
$b sleep 2
sockets() {
    $b netstat -lntue
    for p in /proc/[0-9]*; do
        case "$($b readlink "$p/exe")" in */ix3000|*/device_service|*/miniupnpd) ;; *) continue;; esac
        for f in "$p"/fd/*; do
            dest=$($b readlink "$f")
            case "$dest" in socket:*) echo "$p $($b cat "$p/comm") $dest";; esac
        done
    done
}
echo '=== LAB: after rcS ==='
$b ps -o pid,ppid,stat,args | $b grep -v '\['
sockets
echo '=== LAB: mount volatile config and use guest PL031 RTC ==='
$b mount -t tmpfs -o size=16m tmpfs /config
$b mkdir -p /config/onvif /config/param /syslog /dev/misc /var/lock /var/tmp
$b ln -s /dev/rtc0 /dev/misc/hi_rtc
$b ln -s /dev/rtc0 /dev/misc/hc_rtc
$b ls -l /dev/rtc0 /dev/misc/*rtc
# rcS normally mounts a 5 MiB tmpfs here. Allow space for both expanded executables.
if $b grep -q ' /myapp tmpfs ' /proc/mounts; then
    $b mount -o remount,size=16m /myapp
fi
$b tar xzf /usr/ix3000.tar -C /myapp
$b tar xzf /usr/device_service.tgz -C /myapp
cd /myapp
$b ls -l
export OPENSSL_armcap=5
echo '=== LAB: direct application launches (no /usr/run) ==='
run_app() {
    echo "launching $1"
    "$1"
    echo "exit $1 rc=$?"
}
run_app /myapp/ix3000 &
$b sleep 2
run_app /myapp/device_service &
$b sleep 3
echo '=== LAB: first app snapshot ==='
$b ps -o pid,ppid,stat,args | $b grep -v '\['
sockets
echo '=== LAB: separate miniupnpd test with packaged config ==='
run_upnp() {
    /sbin/miniupnpd -d -f /etc/miniupnpd.conf
    echo "exit miniupnpd rc=$?"
}
run_upnp &
$b sleep 18
$b ip addr show dev eth0
echo '=== LAB: netstat begin ==='
sockets
echo '=== LAB: netstat end ==='
$b ps -o pid,ppid,stat,args | $b grep -v '\['
echo '=== LAB: HTTP window ==='
$b sleep 20
echo '=== LAB: netstat final ==='
sockets
$b ps -o pid,ppid,stat,args | $b grep -v '\['
echo '=== LAB: end ==='
$b poweroff -f
$b sleep 30
