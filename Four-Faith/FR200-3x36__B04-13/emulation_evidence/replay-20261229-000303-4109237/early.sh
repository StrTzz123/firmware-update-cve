#!/bin/sh
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /tmp/var/run /tmp/var/log /tmp/var/tmp /tmp/etc
mount -t devpts devpts /dev/pts
mode=$(cat /lab/mode)
echo "[lab] mode=$mode pid=$$"
for i in mii pcnet32; do
  /lab/busd --insmod /lab/$i.ko || insmod /lab/$i.ko
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 down
ip link set eth0 name br0
ifconfig br0 192.168.4.1 netmask 255.255.255.0 up
if [ "$mode" != native ]; then
  /lab/busd --sock /lab/nvram_socket --ctl-sock /lab/busd_ctl.sock --bus nvram --seed-json /lab/seed.json </dev/null >/lab/busd.log 2>&1 &
  for t in 1 2 3 4 5; do [ -S /lab/nvram_socket ] && break; sleep 1; done
  if [ ! -S /lab/nvram_socket ]; then echo '[lab] NVRAM service unavailable'; cat /lab/busd.log; fi
  export LD_PRELOAD=/lab/libnvram_busd.so
  echo "[lab] NVRAM lan_ipaddr=$(nvram get lan_ipaddr)"
fi
# The emulated board has no physical reset key. Keep the original binary in the archive.
printf '#!/bin/sh\nexit 0\n' >/lab/no-button
chmod 755 /lab/no-button
mount -o bind /lab/no-button /sbin/resetbutton && echo '[lab] no physical reset key (guest-only file bind)'
grep ' /sbin/resetbutton ' /proc/mounts
/lab/observe </dev/null >/dev/console 2>&1 &
echo '[lab] exec /sbin/init'
exec /sbin/init
