#!/bin/bash
# Fetch the third-party pieces the emulated guest needs. Nothing is installed on
# the host; everything lands under the scratch directory given as $1:
#   busybox.deb   Debian busybox-static 1.35 (armhf)  -> shell / utilities / httpd
#   android19.zip Google Android API 19 armeabi-v7a system image
#                 -> /system/bin/linker, mksh and the Bionic libraries the
#                    firmware's binaries are built against (Android 4.4, NDK)
#   vendor-ota.img  the vendor's own OTA package for AV-04SD 3.14.2 (public CDN,
#                 plain HTTP) - only used as a control sample for bas_upd
W="$1"
mkdir -p "$W" && cd "$W" || exit 1
BB=https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armhf.deb
OTA=http://cdn.bas-ip.com/firmware/ota/individual-panels/av-04sd/av-04sd-3.14.2-ota.img
HERE=$(cd "$(dirname "$0")" && pwd)
( curl -q -fsSL --retry 2 --connect-timeout 15 --max-time 150 "$BB" -o busybox.deb; echo "curl rc=$?"
  echo "2f68dbeaebeda49f3cde34ac421d5add85fb1c837ff7c4a4971945340d9d66ff  busybox.deb" | sha256sum -c -
) > busybox.log 2>&1 &
( curl -q -fsSL --connect-timeout 15 --max-time 280 "$OTA" -o vendor-ota.img; echo "curl rc=$?"
  ls -l vendor-ota.img 2>&1; sha256sum vendor-ota.img 2>&1 ) > ota.log 2>&1 &
python3 -I "$HERE/fetch_android.py" "$W" > android.log 2>&1 &
p1=$!; p2=$!; p3=$!
wait $p2; cat busybox.log
wait $p1; tail -3 android.log
wait $p3; cat ota.log
ls -la
