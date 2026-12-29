#!/bin/bash
set -euo pipefail
cd _work
url=https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armhf.deb
echo "$url"
curl -q -fsSL --retry 2 --max-time 100 "$url" -o busybox.deb
sha256sum busybox.deb
dpkg-deb -x busybox.deb bb
file bb/bin/busybox
url=https://dl.google.com/android/repository/sys-img/android/armeabi-v7a-19_r05.zip
echo "$url"
curl -q -fsSL --retry 1 --max-time 210 "$url" -o api19.zip
echo 'd1a5fd4f2e1c013c3d3d9bfe7e9db908c3ed56fa  api19.zip' | sha1sum -c -
sha256sum api19.zip
unzip -l api19.zip | head -28 || :
unzip -p api19.zip '*/system.img' > system.img
file system.img
od -Ax -tx1z -N 80 system.img
