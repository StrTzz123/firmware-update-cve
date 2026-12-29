#!/bin/sh
# Guest observer for the B12-09 PoC run. Derived from emulation_evidence/observe-nics.sh (Codex).
# Change vs. Codex run: /data is a tmpfs whose mount source is "ubi0:data" so that the vendor
# goahead start-up check `df | grep ubi | grep data` (goahead@0x89f90) sees the UBI data volume
# that exists on the real device. No vendor binary or vendor script is modified.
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
    echo "[B12] end netstat"
    echo "[B12] begin network"
    ifconfig -a
    df
    md5sum /b12/Config
    echo "[B12] end network"
}
sleep 3
mkdir -p /b12/no-modules
mount -o bind /b12/no-modules /lib/modules/3.14.43
echo "[B12] isolated 3.14.43 modules for 6.1 kernel rc=$?"
{ echo '#!/bin/sh'; echo 'export LD_PRELOAD=/b12/flash.so'; echo 'export PATH=/b12/fake:$PATH'; cat /etc/rc.common; } > /b12/rc.common
chmod +x /b12/rc.common
mount -o bind /b12/rc.common /etc/rc.common
echo "[B12] guest rc environment rc=$?"
sed 's|^[[:space:]]*goahead\&$|    ( echo "[B12] goahead started"; goahead; echo "[B12] goahead exit=$?" ) >/b12/web.log 2>\&1 \&|' /etc/init.d/drayRC > /b12/drayRC
chmod +x /b12/drayRC
mount -o bind /b12/drayRC /etc/init.d/drayRC
echo "[B12] drayRC logging rc=$?"
sleep 6
mkdir -p /dev/mtd
cat > /b12/mtd <<'EOT'
dev:    size   erasesize  name
mtd0: 00200000 00020000 "Config"
mtd1: 00080000 00020000 "0:APPSBLENV"
mtd2: 00200000 00020000 "Factory"
EOT
dd if=/dev/zero of=/b12/Config bs=65536 count=32
echo "ubootversion=$(cat /usr/loader/version)" >/b12/bootenv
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
( . /sbin/config.sh; echo "[B12] simulated model $CONFIG_MODEL" )
for mod in virtio_mmio failover net_failover virtio_net; do
  /sbin/insmod /b12/$mod.ko
  echo "[B12] module $mod rc=$?"
done
sleep 1
ifconfig lo 127.0.0.1 up
# Real device: UBI volume "data" is mounted at /data. Guest: tmpfs with the same mount source name.
mkdir -p /data
mount -t tmpfs -o size=16m ubi0:data /data
echo "[B12] guest /data mount rc=$?"
df | grep ubi | grep data
echo "[B12] /data df pipeline rc=$?"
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
# the two extra NICs carry the names goahead probes for at start-up (`ifconfig -a | grep "^ath0"` / "^ath90",
# goahead@0x8719c/0x87250), so its 30x sleep(2) "Wait for 5G Interface" loops are skipped as on real hardware
/usr/sbin/ip link set dev aux0 name ath0
/usr/sbin/ip link set dev aux1 name ath90
ifconfig ath0 up
ifconfig ath90 up
ifconfig br0 192.168.1.2 netmask 255.255.255.0 up
sample early
i=0
while [ $i -lt 110 ]; do
  if netstat -lnt 2>/dev/null | grep -qE ':(80|443) .*LISTEN'; then break; fi
  i=$((i+1))
  sleep 2
done
echo "[B12] web listener wait loops=$i"
sleep 8
sample final
echo "[B12] begin goahead"
tail -60 /b12/web.log
echo "[B12] end goahead"
echo "[B12] begin nvram"
for key in Login Password lan_ipaddr HTTP_ServerPort HTTPS_ServerPort HostName; do
  echo "$key=$(LD_PRELOAD=/b12/flash.so nvram_get "$key")"
done
echo "[B12] end nvram"
echo "[B12] begin goahead-env"
for p in $(pidof goahead); do echo "goahead pid=$p"; tr '\0' '\n' < /proc/$p/environ | grep -E '^(PATH|LD_PRELOAD)='; done
echo "[B12] end goahead-env"
echo "[B12] begin state"
ubus call system board
echo "[B12] end state"
echo "[B12] snapshot ready"
echo "[B12] snapshot ready"
n=0
while [ $n -lt 60 ]; do
  n=$((n+1))
  echo "[B12] tick $n uptime=$(cut -d' ' -f1 /proc/uptime)"
  ps | grep -vE 'grep|observe.sh| rc.common' | cut -c1-120 | head -45
  netstat -lnt 2>/dev/null | grep LISTEN
  echo "  br0 addr: $(ifconfig br0 | sed -n 's/.*inet addr:\([0-9.]*\).*/\1/p')"
  ubus call log read '{"stream":false,"lines":600}' 2>/dev/null | grep -iE "wlogin|login from" | tail -4 | cut -c1-150
  echo "  web.log tail:"; tail -3 /b12/web.log | cut -c1-110
  gp=$(pidof goahead); echo "  goahead wchan=$(cat /proc/$gp/wchan 2>/dev/null) children=$(cat /proc/$gp/task/*/children 2>/dev/null | tr "\n" " ")"
  sleep 15
done
