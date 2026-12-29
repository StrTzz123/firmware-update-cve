#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
sample() {
    echo "[B12] $1"
    cat /proc/uptime
    cat /proc/1/comm
    echo "[B12] begin ps"
    ps | head -120
    echo "[B12] end ps"
    echo "[B12] begin netstat"
    netstat -lntu
    if [ "$(ls /proc | wc -l)" -lt 300 ]; then netstat -lntup; fi
    echo "[B12] end netstat"
    echo "[B12] begin network"
    ifconfig -a
    cat /proc/mtd
    echo "[B12] end network"
}
sleep 3
# Temporary, file-backed models inside guest RAM only. Keep firmware defaults.
mkdir -p /dev/mtd
cat > /b12/mtd <<'EOT'
dev:    size   erasesize  name
mtd0: 00200000 00020000 "Config"
mtd1: 00080000 00020000 "0:APPSBLENV"
EOT
dd if=/dev/zero of=/b12/Config bs=65536 count=32
echo "ubootversion=$(cat /usr/loader/version)" >/b12/bootenv
ln -sf /b12/Config /dev/mtd0
ln -sf /b12/bootenv /dev/mtd1
ln -sf /b12/Config /dev/mtd/0
ln -sf /b12/bootenv /dev/mtd/1
mount -o bind /b12/mtd /proc/mtd
echo "[B12] guest RAM MTD description mount rc=$?"
cat /proc/mtd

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
sleep 32
sample boot
echo "[B12] begin syslog"
logread 2>&1 | tail -120
echo "[B12] end syslog"
echo "[B12] Config file usage"; ls -l /b12/Config; md5sum /b12/Config
echo "[B12] begin dmesg"
dmesg
echo "[B12] end dmesg"
echo "[B12] snapshot ready"
