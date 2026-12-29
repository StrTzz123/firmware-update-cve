#!/usr/bin/env bash
set -euo pipefail
# Same extracted tree as the first boot, with a second, disconnected NIC.
cd "$W/rootfs"
sed '/^\$bb ifconfig eth0 /c\
for nic in eth0 eth1; do\
    if [ "$(cat /sys/class/net/$nic/address)" = "52:54:00:09:02:01" ]; then\
        $bb ifconfig "$nic" 192.168.76.10 netmask 255.255.255.0 up\
    else\
        $bb ifconfig "$nic" up\
    fi\
done' "$OUT/guest-init.sh" >lab/init
sed '/^sleep 5$/,$d' "$OUT/observe.sh" >lab/observe
cat "$OUT/server-check.sh" >>lab/observe
chmod 755 lab/init lab/observe
find . -print0 | cpio --null -o --format=newc --owner=0:0 --quiet >"$W/virt.cpio"
