#!/bin/sh
# Lab init (rdinit=/lab/early) for the B04-13 PoC run. Mounts the basic file systems,
# brings up the emulated NIC as "br0", starts the NVRAM stand-in seeded with the vendor
# /etc/defaults.bin and then hands over to the unmodified vendor /sbin/init (PID 1).
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts /tmp/var/run /tmp/var/log /tmp/var/tmp /tmp/etc
mount -t devpts devpts /dev/pts
echo "[lab] rdinit pid=$$"
for i in mii pcnet32; do
  /lab/busd --insmod /lab/$i.ko || insmod /lab/$i.ko
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 down
ip link set eth0 name br0
ifconfig br0 192.168.4.1 netmask 255.255.255.0 up
# NVRAM stand-in seeded with the factory defaults of this firmware
/lab/busd --sock /lab/nvram_socket --ctl-sock /lab/busd_ctl.sock --bus nvram --seed-json /lab/seed.json </dev/null >/lab/busd.log 2>&1 &
for t in 1 2 3 4 5; do [ -S /lab/nvram_socket ] && break; sleep 1; done
if [ ! -S /lab/nvram_socket ]; then echo '[lab] NVRAM service unavailable'; cat /lab/busd.log; fi
export LD_PRELOAD=/lab/libnvram_busd.so
echo "[lab] NVRAM lan_ipaddr=$(nvram get lan_ipaddr) http_enable=$(nvram get http_enable) http_username=$(nvram get http_username) http_passwd=$(nvram get http_passwd) telnetd_enable=$(nvram get telnetd_enable) remote_management=$(nvram get remote_management)"
# Two vendor watchdogs are neutralised with guest-only bind mounts (the firmware image is
# not modified): resetbutton (no physical reset key on the emulated board) and the cron
# job check_ps (it SIGKILLs the emulated httpd as "hanging" every two minutes).
printf '#!/bin/sh\nexit 0\n' >/lab/noop
chmod 755 /lab/noop
mount -o bind /lab/noop /sbin/resetbutton && echo '[lab] resetbutton stub bound (no physical reset key)'
mount -o bind /lab/noop /sbin/check_ps && echo '[lab] check_ps stub bound (vendor cron watchdog)'
/lab/observe </dev/null >/dev/console 2>&1 &
echo '[lab] exec /sbin/init'
exec /sbin/init
