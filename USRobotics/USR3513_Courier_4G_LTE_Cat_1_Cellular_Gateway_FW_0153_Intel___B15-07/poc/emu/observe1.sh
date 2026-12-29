#!/bin/sh
# Lab instrumentation for a disposable QEMU guest (NOT part of the firmware or the PoC).
# Run 1 (attack): records the pre-attack state on the SD card, attaches the emulated NIC to
# the vendor bridge and mirrors the vendor updater's progress to the kernel log.
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 LC_ALL=C
D=/media/realroot/observed
mkdir -p "$D"
exec > /run/b1507-observer.log 2>&1
k() { echo "<5>$*" > /dev/kmsg; }
k "B1507-LAB: observer started (uptime $(cut -d' ' -f1 /proc/uptime) s)"

# 1. wait for the vendor web server
i=0
while [ $i -lt 90 ]; do
	if netstat -lnt 2>/dev/null | grep -q '192.168.10.250:80'; then break; fi
	sleep 1
	i=$((i + 1))
done
k "B1507-LAB: lighttpd listens on 192.168.10.250:80 after ${i} s"

# 2. attach the QEMU USB NIC (usb0) to the bridge the vendor scripts created (br0)
if [ -d /sys/class/net/usb0 ]; then
	ip link set usb0 up
	ip link set usb0 master br0
fi
sleep 3

# 3. pre-attack snapshot (vendor files, before anything is sent to the device)
cp /etc/lighttpd.d/.syspasswd "$D/syspasswd.txt"
cp /etc/lighttpd.d/lighttpd_auth.conf "$D/lighttpd_auth.conf"
sed -n '1,5p' /media/realroot/nvram.ini > "$D/nvram_system.txt"
cp /media/realroot/.back_password "$D/back_password.txt" 2>/dev/null
cat /etc/version.conf > "$D/version.txt"; echo >> "$D/version.txt"
cat /proc/version > "$D/uname.txt"
systemctl --no-pager show -p Id -p ActiveState -p SubState -p MainPID upgradefw.service \
	lighttpd.service prepdevice.service > "$D/state.txt" 2>&1
systemctl --no-pager --failed > "$D/failed.txt" 2>&1
netstat -lntp > "$D/netstat-lntp.txt" 2>&1
ls -la /var/volatile /media/realroot /media/realroot/boot/grub > "$D/ls_before.txt" 2>&1
sed -n '1,3p' /media/realroot/boot/grub/grub.conf > "$D/grub_before.txt" 2>&1
sync
k "B1507-LAB: probe window open"

# 4. read-only monitor until the vendor updater reboots the device
last=""
while :; do
	z=$(ls -l /var/volatile/lte57xfw.zip 2>/dev/null | awk '{print $5}')
	l=$(tail -n 1 /media/realroot/upgradefw.log 2>/dev/null)
	if [ "$z|$l" != "$last" ]; then
		k "B1507-LAB: lte57xfw.zip=${z:-absent} fwlog: $l"
		last="$z|$l"
	fi
	sleep 2
done
