#!/bin/bash
set -euo pipefail
# Run after systemd-wait.sh. Give failed units a single attempt and report their status.
mkdir -p out/systemd-once _work/sys/etc/systemd/system
for svc in systemd-networkd systemd-logind systemd-resolved systemd-timesyncd; do
  d=_work/sys/etc/systemd/system/$svc.service.d
  mkdir -p "$d"
  printf '[Service]\nRestart=no\n' >"$d/lab.conf"
done
sed 's/^#DefaultTimeoutStartSec=90s/DefaultTimeoutStartSec=25s/' _work/rootfs/etc/systemd/system.conf >_work/sys/etc/systemd/system.conf
sed -e 's/ -lt 16/ -lt 10/' -e '/^systemctl --no-pager list-jobs/a journalctl --no-pager -b -p err -n 24' out/systemd-wait/observe >_work/sys/lab/observe
chmod 755 _work/sys/lab/observe
cp _work/sys/lab/observe out/systemd-once/
( cd _work/sys; find . \( -type f -o -path ./lab -o -path './etc/systemd/system/*.service.d' \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/sys.cpio
cpio -it <_work/sys.cpio >out/systemd-once/overlay.txt
cat _work/base.cpio _work/sys.cpio >_work/boot.cpio
python out/launch.py systemd-once
