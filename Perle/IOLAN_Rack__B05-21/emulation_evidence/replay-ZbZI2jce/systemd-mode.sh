#!/bin/bash
set -euo pipefail
mkdir -p out/systemd _work/sys/lab _work/sys/etc/systemd/network
cp _work/extra/lab/*.ko _work/sys/lab/
cp _work/rootfs/etc/inittab _work/sys/etc/inittab
# Initial attempt. The final MMC line is deleted before sed can append tmpfs. See systemd-wait.sh.
sed -e '/^\/dev\/mmc/d' -e '$a tmpfs /product tmpfs defaults 0 0' _work/rootfs/etc/fstab >_work/sys/etc/fstab
sed 's|^DHCP=yes|Address=192.168.0.1/24|' _work/rootfs/etc/systemd/network/10-eth.network >_work/sys/etc/systemd/network/10-eth.network
for name in fstab systemd/network/10-eth.network; do
 diff -u _work/rootfs/etc/$name _work/sys/etc/$name || [ "$?" = 1 ]
done >out/systemd/mount-network.diff
sed '/^\/lab\/observe/,$d' out/lab-init >_work/sys/lab-init
cat >>_work/sys/lab-init <<'EOF'
/lab/observe </dev/null >/dev/console 2>&1 &
echo "=== lab-init: handing PID 1 to /init (systemd) ==="
exec /init
EOF
sed '/^i=0/,$d' out/observe >_work/sys/lab/observe
cat >>_work/sys/lab/observe <<'EOF'
sleep 20
echo '=== SYSTEMD STATUS ==='
systemctl --no-pager is-system-running
systemctl --no-pager --failed
systemctl --no-pager is-active multi-user.target
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
EOF
sed -n '/^report before/,$p' out/observe | sed '/^report final/a systemctl --no-pager is-active multi-user.target' >>_work/sys/lab/observe
chmod 755 _work/sys/lab-init _work/sys/lab/observe
cp _work/sys/{lab-init,lab/observe} out/systemd/
( cd _work/sys; find . \( -type f -o -path ./lab \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/sys.cpio
cat _work/base.cpio _work/sys.cpio >_work/boot.cpio
python out/launch.py systemd
