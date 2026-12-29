#!/bin/bash
set -euo pipefail
mkdir -p out/systemd-wait _work/sys/etc/systemd/network
# Continue from the systemd test image, with an explicit RAM-backed product mount.
sed '/^\/dev\/mmc/d' _work/rootfs/etc/fstab >_work/sys/etc/fstab
echo 'tmpfs /product tmpfs defaults 0 0' >>_work/sys/etc/fstab
diff -u _work/rootfs/etc/fstab _work/sys/etc/fstab >out/systemd-wait/fstab.diff || [ "$?" = 1 ]
sed '/^sleep 20/,$d' out/systemd/observe >_work/sys/lab/observe
cat >>_work/sys/lab/observe <<'EOF'
sleep 22
echo '=== Waiting for Multi-User System ==='
n=0
while [ "$n" -lt 16 ]; do
  cat /proc/uptime
  systemctl --no-pager is-active multi-user.target && break
  n=$((n+1))
  sleep 8
done
echo '=== SYSTEMD STATUS ==='
systemctl --no-pager is-system-running
systemctl --no-pager --failed
systemctl --no-pager list-jobs
systemctl --no-pager is-active multi-user.target
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
EOF
sed -n '/^report before/,$p' out/systemd/observe | sed 's/^sleep 18$/sleep 8/' >>_work/sys/lab/observe
cp _work/sys/lab/observe out/systemd-wait/
chmod 755 _work/sys/lab/observe
( cd _work/sys; find . \( -type f -o -path ./lab \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/sys.cpio
cat _work/base.cpio _work/sys.cpio >_work/boot.cpio
python out/launch.py systemd-wait
