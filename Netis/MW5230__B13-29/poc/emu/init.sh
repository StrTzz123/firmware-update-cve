#!/lab/busybox sh
# B13-29 guest PID 1 (helper BusyBox from Debian, static mips).  It only prepares the
# environment and then hands PID 1 to the vendor /sbin/init (BusyBox v1.00-pre8), which
# runs the vendor boot script /etc/profile -> boa, dnrd, udhcpd, miniigd, ...
B=/lab/busybox
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
export HOME=/ TERM=vt100
$B mount -t proc proc /proc
$B mount -t devtmpfs devtmpfs /dev
$B mkdir -p /var/tmp /var/sys /var/run /var/log /dev/pts
$B mount -t sysfs sysfs /var/sys
$B mount -t devpts devpts /dev/pts
for m in mii pcnet32 llc stp bridge dummy x_tables xt_tcpudp ip_tables iptable_filter iptable_mangle; do
	$B insmod /lab/$m.ko
done
# Emulated NOR flash: one 16 MiB RAM-backed MTD device (mtdram) = mtd0/mtdblock0.  (phram at a
# `mem=`-reserved address was tried as well, but this Debian Malta kernel stops booting right after
# "User-defined physical RAM map" when mem= is given.)
$B insmod /lab/mtd.ko
$B insmod /lab/mtdram.ko total_size=16384 erase_size=64
$B insmod /lab/mtd_blkdevs.ko
$B insmod /lab/mtdblock.ko
# Vendor names for the firmware partition are aliases of the emulated MTD device.
$B mknod /dev/mtdblock1 b 31 0
$B mknod /dev/mtdc1 c 90 0
$B mknod /dev/mtdc2 c 90 0
if [ "$1" = vendor ]; then
	# Device state: the router runs the original vendor image V2.2.39550.
	$B dd if=/lab/vendor.bin of=/dev/mtdblock0 2>/dev/null
fi
$B ip link set dummy0 name eth1
$B ifconfig lo 127.0.0.1 up
$B ifconfig eth0 192.168.1.1 netmask 255.255.255.0 up
echo "=== B13 guest ready: mode=$1 ==="
echo "[proc/mtd] `$B cat /proc/mtd`"
echo "[lab] `$B sha256sum /lab/vendor.bin /lab/evil.bin /lab/evil_badsum.bin 2>/dev/null`"
# Vendor AP MIB storage: RAM file (same trick as the Codex evidence run).
$B dd if=/dev/zero of=/dev/mtd bs=1M count=16 2>/dev/null
/bin/flash default
echo "=== B13 flash default rc=$? ==="
echo "=== B13 exec /sbin/init ==="
exec /sbin/init
