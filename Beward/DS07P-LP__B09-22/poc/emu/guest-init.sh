#!/bin/busybox sh
# Lab init for the B09-22 (Beward DS07P-LP 3.1.0.0.4.27) full-system emulation.  NOT vendor software.
# The vendor ZIP is a file-level upgrade package: it ships no init, no libc and no shell, so the
# initramfs is "vendor files + Debian armel runtime (see build_initramfs.sh) + this script".
# The vendor program /usr/ix3000 is started unmodified with the console as stdout/stderr, so its
# log and the output of the children of system() land in the guest console (console.log).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
ln -sf /bin/busybox /sbin/ifconfig
ln -sf /bin/busybox /sbin/route
mkdir -p /dev/pts /dev/shm /var/log /var/tmp /var/run /var/lock /config
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
# volatile configuration directory (lost at power-off)
mount -t tmpfs tmpfs /config
mkdir -p /config/param /config/onvif
ulimit -c 0
hostname lab-arm
echo '=== LAB: temporary init ==='
uname -a
for m in virtio_mmio failover net_failover virtio_net virtio-rng virtio_console; do
  insmod "/lab/$m.ko" || echo "[lab] insmod $m failed"
done
sleep 1
ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
# Operator channel (lab only): one non-interactive /bin/sh per TCP connection on guest port 2222,
# reachable from the host through 127.0.0.1 only (QEMU slirp restrict=on + hostfwd).
nc -ll -p 2222 -e /bin/sh &
export LD_LIBRARY_PATH=/lib:/usr/lib
echo '=== LAB: unmodified vendor program ==='
/lib/ld-linux.so.3 --list /usr/ix3000
md5sum /usr/ix3000
echo '=== LAB: launching unmodified /usr/ix3000 ==='
(
  cd /usr
  exec ./ix3000
) &
for i in $(seq 1 150); do
  if netstat -lnt 2>/dev/null | grep -q ':80 '; then break; fi
  sleep 1
done
sleep 4
echo '[lab] listening sockets:'
netstat -lnt
echo '=== LAB: HTTP window ==='
# PID 1 must never exit
while :; do sleep 30; done
