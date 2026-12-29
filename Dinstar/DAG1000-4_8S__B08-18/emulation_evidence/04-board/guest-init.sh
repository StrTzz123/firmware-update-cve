#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin HOME=/root LC_ALL=C
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s
mount -t proc proc /proc
mount -t sysfs sys /sys
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
ulimit -c 0
uname -a
for m in virtio_mmio virtio-rng failover net_failover virtio_net; do insmod /lab/$m.ko; done
sleep 1
ip link set lo up
ip link set eth0 up
ip addr add 192.168.0.1/24 dev eth0
ip -4 addr show
snapshot() {
    echo "===== $1 uptime $(cut -d' ' -f1 /proc/uptime) ====="
    refresh_pids
    ps w | grep -v '\['
    ip -4 addr show
    echo "NETSTAT_BEGIN $1"
    /bin/busybox netstat -lntu
    echo "NETSTAT_END $1"
    for pid in $(pidof app); do
        echo "app pid=$pid"
        grep -E '^(State|Threads):' /proc/$pid/status
        cat /proc/$pid/wchan; echo
        ls -l /proc/$pid/fd | grep 'socket:'
    done
}
echo '=== Loader without supplemental DSOs ==='
/lib/ld-linux-armhf.so.3 --list /tmp/app
echo "loader before rc=$?"
echo '=== Adding empty DSOs (SONAME only, no supplied functions) ==='
cp /lab/compat/* /lib/
/lib/ld-linux-armhf.so.3 --list /tmp/app
echo "loader after rc=$?"
sha256sum /tmp/app
echo '=== Starting package rc.start ==='
export LD_BIND_NOW=1
insmod /lab/softdog.ko soft_margin=120 soft_noboot=1
ls -l /dev/watchdog*
echo '=== Real /proc/version, then synthetic text derived from module vermagic and compiler ==='
cat /proc/version
echo 'Linux version 4.4.143 (lab@qemu) (gcc version 6.4.0 (Buildroot 2018.02-rc3-g9619d32) ) #1 SMP PREEMPT Mon Dec 14 15:49:20 CST 2026' >/run/version.txt
# Keep the live guest procfs available. Construct only board-specific text locally.
mkdir /run/linux-proc
mount -o bind /proc /run/linux-proc
mount -t tmpfs tmpfs /proc
for path in /run/linux-proc/*; do
    case "${path##*/}" in version|[0-9]*) continue ;; esac
    ln -s "$path" "/proc/${path##*/}"
done
cp /run/version.txt /proc/version
echo '=== Synthetic board values for guest only ==='
for kv in resistance_flag=0 board_version=6 port_num=32 with_dtu=0 second_flash_type=spinor; do
    echo "$kv"
    echo "${kv#*=}" > "/proc/${kv%=*}"
done
refresh_pids() {
    for path in /run/linux-proc/[0-9]*; do ln -snf "$path" "/proc/${path##*/}"; done
}
refresh_pids
cat /proc/version
/lab/strace -ff -o /run/boottrace -e trace=open,openat,bind,listen,exit_group /flash/rc.start &
rc_pid=$!
sleep 10
snapshot first
for n in $(seq 1 45); do
    grep -q 'start app ret:' /backup/apps/run.log 2>/dev/null && break
    sleep 1
done
sleep 6
snapshot second
echo "=== run.log ==="
[ ! -f /backup/apps/run.log ] || tail -n 50 /backup/apps/run.log
[ ! -e /tmp/app ] || sha256sum /tmp/app
echo '=== Startup diagnostics for app only ==='
for f in /run/boottrace.*; do
    if grep -q '/lib/libcodecarm.so".*O_CLOEXEC' "$f"; then
        echo "$f"
        tail -n 38 "$f"
    fi
done
echo 'LAB_PROBE_NOW'
sleep 10
snapshot last
echo 'LAB_FINISHED'
poweroff -f
sleep 20
