#!/bin/bash
set -euo pipefail
cd _work
for pkg in libs/libselinux/libselinux1_3.4-1+b6_armhf.deb p/pcre2/libpcre2-8-0_10.42-1_armhf.deb; do
  echo "https://deb.debian.org/debian/pool/main/$pkg"
  curl -q -fSsL --max-time 60 --retry 1 "https://deb.debian.org/debian/pool/main/$pkg" -o "diag/${pkg##*/}"
  sha256sum "diag/${pkg##*/}"
  dpkg-deb -x "diag/${pkg##*/}" diag
done
cp -L diag/lib/arm-linux-gnueabihf/libselinux.so.1 diag/usr/lib/arm-linux-gnueabihf/libpcre2-8.so.0 guest/diag/
