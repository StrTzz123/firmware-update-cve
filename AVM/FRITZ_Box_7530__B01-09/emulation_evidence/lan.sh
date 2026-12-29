#!/bin/sh
# Volatile board metadata for the ARM virt guest. No physical flash or persistent block device.
echo '[lab] preparing synthetic URLADER and RAM flash files'
mkdir -p /lab/sysctl /var/flash /dev/shm
mount -o bind /proc/sys /lab/sysctl || exit 1
mount -t tmpfs tmpfs /proc/sys || exit 1
for d in /lab/sysctl/*; do ln -s "$d" /proc/sys/; done
# Use the firmware's expected LAN device name on the only virtio NIC.
ifconfig eth0 down
ip link set dev eth0 name lan
ifconfig lan 192.168.178.1 netmask 255.255.255.0 up
echo '[lab] configured virtio as lan'
ip -4 addr show dev lan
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
# Volatile, unique test-device values. Never read physical device material.
ln -sf ttyAMA0 /dev/ttyMSM0
random_id() { cat /proc/sys/kernel/random/uuid | tr -d '-' | cut -c "1-$1"; }
printf 'SerialNumber\t%s\nwebgui_pass\t%s\nwlan_key\t%s\nwlan_ssid\tFRITZ!Box 7530 Lab\n' "$(random_id 16)" "$(random_id 16)" "$(random_id 24)" >> /lab/env
chmod 600 /lab/env
while read -r key val; do echo "$val" > "$u/$key"; done </lab/env
echo poweron > "$u/reboot_status"
sed -n 's/^tffs_nodes_list=.*)),\([a-zA-Z0-9_.-]*\)".*/\1/p' /etc/init.d/rc.tffs.sh | while read -r f; do
   [ -n "$f" ] && : >"/var/flash/$f"
done
echo "[lab] simulated flash nodes: $(ls /var/flash | wc -l)"
# A vendor write of 'firmware_info <version>' is a field update on a device.
# Restore the full temporary metadata table after that command on a regular file.
cp /lab/env "$u/env.tmp"
mv "$u/env.tmp" "$u/environment"
(
  i=0
  while [ "$i" -lt 200 ]; do
    if read -r key val < "$u/environment" && [ "$key" = firmware_info ]; then
        cp /lab/env "$u/env.tmp"; mv "$u/env.tmp" "$u/environment"
        echo '[lab] firmware_info write acknowledged, metadata table restored'
        break
    fi
    i=$((i+1)); usleep 50000
  done
) &
echo '[lab] URLADER ready'
(
  i=0
  while [ "$i" -lt 35 ]; do
    sleep 5
    i=$((i+1))
    if [ -d /sys/class/net/lan ] && ! ip -4 addr show dev lan | grep -q '192.168.178.1/24'; then
      echo '[lab] restoring address on lan'
      ifconfig lan 192.168.178.1 netmask 255.255.255.0 up
    fi
  done
) &
