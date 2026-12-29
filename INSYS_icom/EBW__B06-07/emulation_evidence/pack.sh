#!/usr/bin/env bash
set -euo pipefail
cd "$WORK"
case "${MODEL:-ebw}" in
  ebw) system=system_EBW_2.12.22 ;;
  lte) system=system_EBW_L_2.12.22 ;;
  *) exit 2 ;;
esac
mkdir -p overlay/lab
cp "$OUT/lab-init" overlay/lab/init
cp "$OUT/observe.sh" overlay/lab/observe
chmod 755 overlay/lab/init overlay/lab/observe
cp "zip/$system" overlay/lab/system.uimage
tail -c +65 zip/data_EBW_2.12.22 > overlay/lab/data.sqfs
(cd overlay && find lab -print0 | sort -z | cpio --null -o --owner=0:0 -H newc > ../overlay.cpio)
cat "${MODEL:-ebw}.cpio" overlay.cpio > lab.cpio
