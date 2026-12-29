#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/ttyAMA0 >/dev/ttyAMA0 2>&1
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
stty -echo
ulimit -c 0
hostname INSTAR-HD
uname -a
echo "[lab] guest mode $labmode"
for mod in failover net_failover virtio_mmio virtio_net; do
  insmod /lib/modules/$mod.ko || echo "insmod $mod failed"
done
ifconfig lo up
ifconfig eth0 192.168.0.158 netmask 255.255.255.0 up
ifconfig -a
cd /mnt/mtd/ipc
export TZ=UTC
echo '[lab] check dynamic loader before iconv compatibility link'
/lib/ld-linux.so.3 --list ./tmpfs/ipc_server
ln -s libc.so.6 /lib/libiconv_plug.so
echo '[lab] iconv via glibc'
/lib/ld-linux.so.3 --list ./tmpfs/ipc_server
snapshot() {
  echo "[lab] snapshot $1"
  cat /proc/uptime
  ps w
  ifconfig eth0
  echo "--- BEGIN NETSTAT $1 ---"
  netstat -lntu
  echo "--- END NETSTAT $1 ---"
  cat /proc/net/tcp /proc/net/udp
  for p in /proc/[0-9]*; do
    ls -l "$p/fd/" 2>/dev/null | grep socket: | sed "s|^|$p |"
  done
  echo "[lab] ready $1"
  read -r -t 20 answer || echo '[lab] host timeout'
}
case "$labmode" in
  direct)
    mkdir -p tmpfs/sd
    ln -s /mnt/mtd/ipc/tmpfs/sd web/sd
    ln -s /mnt/mtd/ipc/tmpfs web/tmpfs
    touch tmpfs/initTime
    echo '[lab] starting firmware ipc_server directly'
    ( ./tmpfs/ipc_server; echo "[lab] ipc_server exit=$?" ) &
    sleep 5
    snapshot direct
    ;;
  compat)
    echo '[lab] compatibility boot: staged defaults, static eth0, PTY for absent RS485'
    cp -f conf.new/*.ini conf/
    mv conf.new/afterUpdate /lab/afterUpdate
    sed -i '/^dhcp[[:space:]]/s/"y/"n/' conf/config_net.ini
    echo '[network]' >conf/config_priv.ini
    printf 'macaddr = "%s"\n' "$(cat /sys/class/net/eth0/address)" >>conf/config_priv.ini
    mkdir -p /dev/pts
    mount -t devpts devpts /dev/pts
    ln -sf /dev/ptmx /dev/rs485
    for i in 0 1 2 3; do ln -sf /dev/ptmx /dev/ttyS$i; done
    ls -l /dev/rs485 /dev/ptmx /dev/ttyS*
    ( /bin/sh /lab/run-ash; echo "[lab] run-ash exit=$?" ) &
    sleep 14
    snapshot compat14
    sleep 23
    snapshot compat37
    ;;
  vendor)
    echo '[lab] launching package run using stock config_default.zip'
    ( ./run; echo "[lab] run exit=$?" ) &
    sleep 12
    snapshot vendor12
    sleep 20
    snapshot vendor32
    ;;
esac
echo '[lab] end'
sync
poweroff -f
sleep 3
reboot -f
