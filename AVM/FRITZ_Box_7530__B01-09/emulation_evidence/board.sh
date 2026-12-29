#!/bin/sh
# Volatile board metadata for the ARM virt guest. No physical flash or persistent block device.
echo '[lab] preparing synthetic URLADER and RAM flash files'
mkdir -p /lab/sysctl /var/flash /dev/shm
mount -o bind /proc/sys /lab/sysctl || exit 1
mount -t tmpfs tmpfs /proc/sys || exit 1
for d in /lab/sysctl/*; do ln -s "$d" /proc/sys/; done
u=/proc/sys/urlader
mkdir -p "$u"
cat >/lab/env <<'EOF'
HWRevision	236
HWSubRevision	0
ProductID	Fritz_Box_HW236
annex	B
firmware_version	avm
firmware_info	164.08.26
country	049
language	de
maca	52:54:00:01:09:01
macb	52:54:00:01:09:02
macwlan	52:54:00:01:09:03
macwlan2	52:54:00:01:09:04
my_ipaddress	192.168.178.1
EOF
while read -r key val; do echo "$val" > "$u/$key"; done </lab/env
echo poweron > "$u/reboot_status"
sed -n 's/^tffs_nodes_list=.*)),\([a-zA-Z0-9_.-]*\)".*/\1/p' /etc/init.d/rc.tffs.sh | while read -r f; do
   [ -n "$f" ] && : >"/var/flash/$f"
done
echo "[lab] simulated flash nodes: $(ls /var/flash | wc -l)"
# Give the bootloader variables a stable read-only file view. Publish last.
cp /lab/env "$u/env.tmp"
mv "$u/env.tmp" "$u/environment"
mount -o remount,ro /proc/sys || echo '[lab] could not remount metadata read-only'
echo '[lab] URLADER ready'
