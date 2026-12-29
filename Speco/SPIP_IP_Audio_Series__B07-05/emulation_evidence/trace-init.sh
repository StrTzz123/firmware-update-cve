#!/bin/sh
# Running as PID 1 inside the disposable ARM guest.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/app/bin
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm /var/run /var/log /tmp /data /root /mnt /etc
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /tmp
mount -t tmpfs tmpfs /data
mount -t tmpfs tmpfs /app/flash
echo '== LAB init =='
uname -a
cat /proc/cmdline
for m in virtio_mmio failover net_failover virtio_net; do
  insmod /lab/$m.ko || echo "insmod $m failed ($?)"
done
ifconfig lo up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
ifconfig -a
ls -l /app/bin/spk /lib/ld-uClibc.so.0
ls -l /lib
echo '== LAB vendor rc.local =='
if [ -r /lab/board.sh ]; then . /lab/board.sh; fi
/lab/strace -f -qq -o /tmp/bootfiles.log -e trace=execve,open,openat,ioctl,exit_group,bind,listen /bin/sh -x /app/etc/rc.local &
snapshot() {
  echo "== LAB snapshot $1 =="
  cat /proc/uptime
  ps w | grep -vE " \[[^]]*\]$"
  ls -l /tmp/web/www/index.html /tmp/web/www/home.html
  echo "== LAB sockets $1 =="
  netstat -lntu
  cat /proc/net/tcp /proc/net/udp /proc/net/tcp6 /proc/net/udp6
  echo "== LAB sockets end $1 =="
  ifconfig -a
}
sleep 3
snapshot early
sleep 7
echo '== LAB file and device trace =='
grep -E 'execve\("/app/bin/spk"|/dev/|/proc/mtd|/sys/class/gpio|/data/|/flash|bind\(|listen\(|exit_group\(|ioctl\([^,]+, (0x|_IOC|MEM)' /tmp/bootfiles.log | head -180
echo '== LAB trace end =='
snapshot ready
echo '== LAB probe window =='
sleep 18
snapshot late
echo '== LAB finished =='
sync
poweroff -f
while :; do sleep 1; done
