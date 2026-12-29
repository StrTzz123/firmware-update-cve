#!/usr/bin/env bash
set -eu
cd _work/rootfs
echo '### Original firmware start path'
ls -l sbin/init usr/sbin/httpd etc/rcS.d/S99lumens.sh etc/rc5.d/
for f in etc/inittab etc/fstab etc/init.d/lumensap.sh opt/ipnc/init.sh opt/ipnc/autorun_ipnc.sh etc/boa.conf; do
  echo "--- $f ---"
  grep -nvE '^[[:space:]]*(#|$)' "$f" || :
done
echo '### Boa launch example (comment in the image)'
grep -n 'boa ' opt/ipnc/autorun_ipnc.sh
