#!/bin/bash
set -euo pipefail
mkdir -p out/systemd-compat _work/compat/{lab,etc/systemd/network,etc/systemd/system}
s=_work/compat
cp _work/extra/lab/*.ko "$s/lab/"
cp _work/rootfs/etc/inittab "$s/etc/"
sed '/^\/dev\/mmc/d' _work/rootfs/etc/fstab >"$s/etc/fstab"
echo 'tmpfs /product tmpfs defaults 0 0' >>"$s/etc/fstab"
sed 's|^DHCP=yes|Address=192.168.0.1/24|' _work/rootfs/etc/systemd/network/10-eth.network >"$s/etc/systemd/network/10-eth.network"
sed 's/^#DefaultTimeoutStartSec=90s/DefaultTimeoutStartSec=25s/' _work/rootfs/etc/systemd/system.conf >"$s/etc/systemd/system.conf"
for svc in systemd-networkd systemd-logind systemd-resolved systemd-timesyncd; do
  d="$s/etc/systemd/system/$svc.service.d"
  mkdir -p "$d"
  printf '[Service]\nRestart=no\n' >"$d/lab.conf"
done
sed '/^\/lab\/observe/,$d' out/lab-init >"$s/lab-init"
cat >>"$s/lab-init" <<'GUEST'
# Guest RAM only. Do not touch any pre-existing identities.
add_lab_service() {
  if grep -q "^$1:" /etc/group || grep -q "^$1:" /etc/passwd; then return; fi
  if grep -q "^[^:]*:[^:]*:$2:" /etc/group /etc/passwd; then return; fi
  echo "$1:!:$2:" >>/etc/group
  if [ "$3" = daemon ]; then echo "$1:!:$2:$2:QEMU service:/:/bin/false" >>/etc/passwd; fi
  echo "RAM-only $3: $1 ($2)"
}
add_lab_service systemd-timesync 871 daemon
add_lab_service systemd-network 872 daemon
add_lab_service systemd-resolve 873 daemon
add_lab_service messagebus 874 daemon
add_lab_service utmp 875 group
add_lab_service systemd-journal 876 group
/lab/observe </dev/null >/dev/console 2>&1 &
echo '=== lab-init: handing PID 1 to /init (systemd) ==='
exec /init
GUEST
sed '/^i=0/,$d' out/observe >"$s/lab/observe"
cat >>"$s/lab/observe" <<'GUEST'
sleep 22
n=0
while [ "$n" -lt 8 ]; do
  cat /proc/uptime
  systemctl --no-pager is-active multi-user.target && break
  n=$((n+1))
  sleep 8
done
echo '=== SYSTEMD STATUS ==='
systemctl --no-pager is-system-running
systemctl --no-pager --failed
systemctl --no-pager list-jobs
journalctl --no-pager -b -p err -n 22
systemctl --no-pager is-active multi-user.target
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up
GUEST
sed -n '/^report before/,$p' out/observe | sed -e 's/^sleep 18$/sleep 8/' -e '/^report final/a systemctl --no-pager is-active multi-user.target' >>"$s/lab/observe"
chmod 755 "$s/lab-init" "$s/lab/observe"
cp "$s"/{lab-init,lab/observe} out/systemd-compat/
( cd "$s"; find . \( -type f -o -path ./lab -o -path './etc/systemd/system/*.service.d' \) -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >_work/compat.cpio
cat _work/base.cpio _work/compat.cpio >_work/boot.cpio
python out/launch.py systemd-compat
