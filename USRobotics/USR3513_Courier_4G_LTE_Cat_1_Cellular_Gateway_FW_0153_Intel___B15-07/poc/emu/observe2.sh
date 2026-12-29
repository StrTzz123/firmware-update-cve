#!/bin/sh
# Lab instrumentation for a disposable QEMU guest (NOT part of the firmware or the PoC).
# Run 2 (first boot after the attack): waits for the marker that the attacker-supplied
# rootfs writes, snapshots the running system and powers the VM off.
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 LC_ALL=C
D=/media/realroot/observed2
mkdir -p "$D"
exec > /run/b1507-observer.log 2>&1
k() { echo "<5>$*" > /dev/kmsg; }
k "B1507-LAB: observer started (uptime $(cut -d' ' -f1 /proc/uptime) s)"

i=0
while [ $i -lt 150 ]; do
	if [ -f /media/realroot/POC_MARKER.txt ]; then break; fi
	sleep 1
	i=$((i + 1))
done
k "B1507-LAB: POC_MARKER.txt $( [ -f /media/realroot/POC_MARKER.txt ] && echo present || echo MISSING ) after ${i} s"
sleep 20
cp /media/realroot/POC_MARKER.txt "$D/POC_MARKER.txt" 2>/dev/null
ls -la /lib/systemd/system/b1507-poc-marker.service \
	/etc/systemd/system/multi-user.target.wants/b1507-poc-marker.service > "$D/marker_files.txt" 2>&1
systemctl --no-pager show -p Id -p ActiveState -p SubState -p Result -p ExecMainStatus \
	b1507-poc-marker.service > "$D/state.txt" 2>&1
cat /proc/version > "$D/uname.txt"
ls -la /media/realroot > "$D/ls_realroot.txt" 2>&1
sed -n '1,3p' /media/realroot/boot/grub/grub.conf > "$D/grub_after.txt" 2>&1
sha256sum /media/realroot/image-lspeed-quark.ext3 /media/realroot/bootp1/image-lspeed-quark.ext3 > "$D/sha256_rootimage.txt" 2>&1
sync
cat "$D/state.txt" | tr '\n' ' ' > /dev/kmsg
echo >> /dev/kmsg
k "B1507-LAB: evidence synced, requesting poweroff"
systemctl --no-block poweroff
sleep 600
