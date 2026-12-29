#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '=== LAB: vendor rcS returned; web-path PoC stage starts ==='
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
echo '--- default auto-update settings as reported by the vendor tool ---'
echo "Router.updatetimeenable = `upvelconfig get Router.updatetimeenable 2>&1`"
echo "Router.updatetime        = `upvelconfig get Router.updatetime 2>&1`"
crontab -l 2>&1; ps | grep crond
echo '--- flash stand-ins (exact-size zeroed files) ---'
cp /lab/mtd1.blank /dev/mtdblock1
cp /lab/mtd1.blank /dev/mtdblock5
dd if=/dev/zero of=/dev/mtdblock4 bs=65536 count=256 2>/dev/null
ls -l /dev/mtdblock0 /dev/mtdblock1 /dev/mtdblock4 /dev/mtdblock5
md5sum /dev/mtdblock0 /dev/mtdblock1 /dev/mtdblock4 /dev/mtdblock5
echo '--- emulation aid: the vendor web upload code reads the active bank from /proc/bootbank (an RTL819xD kernel entry that the Malta kernel lacks). Overlay /proc with a ramfs holding a stand-in. ---'
mount -t ramfs ramfs /proc
echo 0 > /proc/bootbank
echo "/proc/bootbank stand-in content: `cat /proc/bootbank`"
echo '--- emulation aid: neutralise reboot in the RAM copy of this guest so that the post-flash state can be read ---'
printf '#!/bin/sh\necho "=== LAB: reboot intercepted (emulation aid) ==="\n' > /lab/noreboot
rm -f /bin/reboot /sbin/reboot
cp /lab/noreboot /bin/reboot
echo '--- flash watcher: prints a partition hash whenever it changes ---'
( p0=""; p1=""; p4=""; p5=""
  while true; do
    h=`md5sum /dev/mtdblock0`; h=${h%% *}; [ "$h" != "$p0" ] && echo "LAB-WATCH mtdblock0 md5=$h" && p0=$h
    h=`md5sum /dev/mtdblock1`; h=${h%% *}; [ "$h" != "$p1" ] && echo "LAB-WATCH mtdblock1 md5=$h" && p1=$h
    h=`md5sum /dev/mtdblock4`; h=${h%% *}; [ "$h" != "$p4" ] && echo "LAB-WATCH mtdblock4 md5=$h" && p4=$h
    h=`md5sum /dev/mtdblock5`; h=${h%% *}; [ "$h" != "$p5" ] && echo "LAB-WATCH mtdblock5 md5=$h" && p5=$h
    sleep 1
  done ) > /dev/console 2>&1 &
echo '=== LAB: READY FOR HTTP ==='
