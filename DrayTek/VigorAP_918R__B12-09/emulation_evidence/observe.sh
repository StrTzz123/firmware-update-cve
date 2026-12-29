#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
sample() {
    echo "[B12] $1"
    cat /proc/uptime
    cat /proc/1/comm
    echo "[B12] begin ps"
    ps
    echo "[B12] end ps"
    echo "[B12] begin netstat"
    netstat -lntup || netstat -lntu
    echo "[B12] end netstat"
    echo "[B12] begin network"
    ifconfig -a
    cat /proc/mtd
    echo "[B12] end network"
}
sleep 3
echo "[B12] virtio setup"
for mod in virtio_mmio failover net_failover virtio_net; do
  /sbin/insmod /b12/$mod.ko
  echo "[B12] module $mod rc=$?"
done
sleep 1
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
sample early
sleep 12
sample intermediate
sleep 24
sample boot
echo "[B12] begin syslog"
logread 2>&1 | tail -120
echo "[B12] end syslog"
echo "[B12] begin mtd-check"
(ralink_init show 2860 2>&1 | head -12 | grep -Ei 'could not open mtd|^error|^failed|no such file or directory|^cannot open|NVRAM CRC ERROR') &
sleep 2
echo "[B12] end mtd-check"
echo "[B12] begin dmesg"
dmesg
echo "[B12] end dmesg"
echo "[B12] snapshot ready"
