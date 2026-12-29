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
    ls -l /dev/mtd*
    strings /dev/mtd1 | grep ubootversion
    md5sum /b12/Config
    head -6 /b12/flash.log
    echo "[B12] end network"
}
sleep 3
mkdir -p /b12/no-modules
mount -o bind /b12/no-modules /lib/modules/3.14.43
echo "[B12] isolated 3.14.43 modules for 6.1 kernel rc=$?"
# Let the original rc.common and its children use the guest flash adapter.
{ echo '#!/bin/sh'; echo 'export LD_PRELOAD=/b12/flash.so'; cat /etc/rc.common; } > /b12/rc.common
chmod +x /b12/rc.common
mount -o bind /b12/rc.common /etc/rc.common
echo "[B12] guest rc environment rc=$?"
# Preserve the S99 startup order, record stdout/stderr and eventual return code.
sed 's|^[[:space:]]*goahead\&$|    ( echo "[B12] goahead started"; goahead; echo "[B12] goahead exit=$?" ) >/b12/web.log 2>\&1 \&|' /etc/init.d/drayRC > /b12/drayRC
chmod +x /b12/drayRC
mount -o bind /b12/drayRC /etc/init.d/drayRC
echo "[B12] drayRC logging rc=$?"
grep 'goahead started' /etc/init.d/drayRC
sleep 6
# Temporary, file-backed models inside guest RAM only. Keep firmware defaults.
mkdir -p /dev/mtd
cat > /b12/mtd <<'EOT'
dev:    size   erasesize  name
mtd0: 00200000 00020000 "Config"
mtd1: 00080000 00020000 "0:APPSBLENV"
mtd2: 00200000 00020000 "Factory"
EOT
dd if=/dev/zero of=/b12/Config bs=65536 count=32
echo "ubootversion=$(cat /usr/loader/version)" >/b12/bootenv
# /sbin/config.sh maps offset 0x9010 and value 8 to AP918R.
dd if=/dev/zero of=/b12/Factory bs=65536 count=32
printf '\010' | dd of=/b12/Factory bs=1 seek=36880 conv=notrunc
ln -sf /b12/Factory /dev/mtd2
ln -sf /b12/Factory /dev/mtd/2
ln -sf /b12/Config /dev/mtd0
ln -sf /b12/bootenv /dev/mtd1
ln -sf /b12/Config /dev/mtd/0
ln -sf /b12/bootenv /dev/mtd/1
mount -o bind /b12/mtd /proc/mtd
echo "[B12] guest RAM MTD description mount rc=$?"
cat /proc/mtd

ls -l /dev/mtd* /b12/bootenv
strings /dev/mtd1 | grep ubootversion
( . /sbin/config.sh; echo "[B12] simulated model $CONFIG_MODEL" )
echo "[B12] virtio setup"
for mod in virtio_mmio failover net_failover virtio_net; do
  /sbin/insmod /b12/$mod.ko
  echo "[B12] module $mod rc=$?"
done
sleep 1
ifconfig lo 127.0.0.1 up
# Keep control traffic on n0 regardless of virtio enumeration order.
mkdir -p /data
for dev in eth0 eth1 eth2; do
  mac=$(cat /sys/class/net/$dev/address)
  case "$mac" in
    *:56) dest=br0 ;;
    *:57) dest=aux0 ;;
    *:58) dest=aux1 ;;
    *) continue ;;
  esac
  /usr/sbin/ip link set dev "$dev" down
  /usr/sbin/ip link set dev "$dev" name "$dest"
done
/usr/sbin/ip link set dev aux0 name eth0
/usr/sbin/ip link set dev aux1 name eth1
ifconfig eth0 up
ifconfig eth1 up
ifconfig br0 192.168.1.2 netmask 255.255.255.0 up
echo "[B12] mtd driver check"
LD_PRELOAD=/b12/flash.so ralink_init show 2860 2>&1 | head -10 | grep -iE 'mtd|no such file|error|failed|invalid|ioctl'
sample early
sleep 12
sample intermediate
sleep 43
sample late
sleep 12
sample boot
echo "[B12] begin goahead"
tail -100 /b12/web.log
echo "[B12] interface and service configuration"
for key in lan_ipaddr HTTP_ServerPort HTTPS_ServerPort; do
  echo "$key=$(LD_PRELOAD=/b12/flash.so nvram_get "$key")"
done
echo "[B12] end goahead"
echo "[B12] begin state"
ubus call system board
ubus call system info
echo "[B12] end state"
sort /b12/flash.log | uniq -c
echo "[B12] begin syslog"
/sbin/logread 2>&1 | tail -100
ubus call log read '{"stream":false,"lines":30}' 2>&1 | grep -iE 'goahead|mtd|error|procd:.*init complete' | head -30
echo "[B12] end syslog"
echo "[B12] Config file usage"; ls -l /b12/Config; md5sum /b12/Config
echo "[B12] begin dmesg"
dmesg
echo "[B12] end dmesg"
echo "[B12] snapshot ready"
