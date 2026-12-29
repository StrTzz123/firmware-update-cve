#!/bin/sh
# B06-15 lab transcript. Runs as root from /lab/start (before the vendor init takes over).
# Vendor binaries are unmodified; the test images in /lab/img are the ones built by poc/make_poc.py.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
BB=/bin/busybox
exec >/dev/ttyS1 2>&1

echo "@@POC start uptime=$($BB cut -d. -f1 /proc/uptime)s"
$BB sleep 3
for mod in mii pcnet32; do
	$BB insmod /lab/$mod.ko
	echo "insmod $mod rc=$?"
done

# wait for the vendor boot (procd rcS finished, uhttpd running)
i=0
while [ "$i" -lt 60 ]; do
	$BB sleep 2; i=$((i+1))
	if [ "$i" -ge 6 ] && [ ! -e /tmp/sys_booting ] && $BB pidof uhttpd >/dev/null; then break; fi
done
# lab-only network: the emulated NIC gets the LAN address (vendor config expects eth2.1)
$BB ifconfig eth0 192.168.1.1 netmask 255.255.255.0 up 2>&1
up=$($BB pidof uhttpd)
echo "@@BOOTED uptime=$($BB cut -d. -f1 /proc/uptime)s pid1=$($BB cat /proc/1/comm) uhttpd_pid=$up"
echo "@@UHTTPD_USER $($BB grep -E '^(Name|Uid|Gid|PPid):' /proc/$up/status | $BB tr '\n' ' ')"
echo "@@PROC_MTD $($BB cat /proc/mtd 2>&1 | $BB tr '\n' ';')"
echo "@@SHADOW_ADMIN $($BB grep '^admin:' /etc/shadow | $BB cut -d: -f1,3)"

echo "@@NET_READY"

# ---------------------------------------------------------------- [1] CLI path: vendor sysupgrade --test
echo "@@CLI_BEGIN"
for f in vendor tampered truncated renamed; do
	$BB cp /lab/img/$f.img /tmp/$f.img
	echo "\$ sysupgrade -T /tmp/$f.img"
	sysupgrade -T /tmp/$f.img </dev/null >/tmp/cli.out 2>&1; rc=$?
	$BB sed 's/^/    | /' /tmp/cli.out
	echo "[exit=$rc]"
done
echo "\$ verify_image /tmp/tampered.img MT7628"
	verify_image /tmp/tampered.img MT7628 2>&1; echo "[exit=$?]"
echo "\$ firmware_verify /tmp/tampered.img        # CRC tool; never called by platform_check_image / sysupgrade"
	firmware_verify /tmp/tampered.img >/tmp/fv.out 2>&1; rc=$?
	$BB sed 's/^/    | /' /tmp/fv.out; echo "[exit=$rc]"
echo "@@CLI_END"

# watcher: report every complete /tmp/firmware.img the web handler stores
(
	last=""; n=0
	while [ "$n" -lt 240 ]; do
		if [ -f /tmp/firmware.img ]; then
			s1=$($BB wc -c </tmp/firmware.img 2>/dev/null | $BB tr -d ' '); $BB sleep 1
			s2=$($BB wc -c </tmp/firmware.img 2>/dev/null | $BB tr -d ' ')
			if [ "$s1" = "$s2" ] && [ -n "$s2" ]; then
				m=$($BB md5sum /tmp/firmware.img | $BB cut -d' ' -f1)
				if [ "$m" != "$last" ]; then echo "@@FIRMWARE_IMG /tmp/firmware.img size=$s2 md5=$m"; last=$m; fi
			fi
		fi
		$BB sleep 1; n=$((n+1))
	done
) &

# ---------------------------------------------------------------- [3] result of the injected command (set by the host)
i=0
while [ "$i" -lt 100 ]; do
	[ -f /tmp/pwned ] && break
	$BB sleep 2; i=$((i+1))
done
if [ -f /tmp/pwned ]; then
	echo "@@PWNED $($BB ls -l /tmp/pwned)"
	echo "@@PWNED_CONTENT_BEGIN"; $BB cat /tmp/pwned; echo "@@PWNED_CONTENT_END"
else
	echo "@@PWNED /tmp/pwned was not created"
fi
