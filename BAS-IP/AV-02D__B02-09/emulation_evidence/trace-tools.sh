#!/bin/bash
set -euo pipefail
cd _work
mkdir -p diag guest/diag
for pkg in s/strace/strace_6.1-0.1_armhf.deb g/glibc/libc6_2.36-9+deb12u14_armhf.deb; do
  echo "https://deb.debian.org/debian/pool/main/$pkg"
  curl -q -fSsL --max-time 60 --retry 1 "https://deb.debian.org/debian/pool/main/$pkg" -o "diag/${pkg##*/}"
  sha256sum "diag/${pkg##*/}"
  dpkg-deb -x "diag/${pkg##*/}" diag
done
cp diag/usr/bin/strace diag/lib/arm-linux-gnueabihf/{ld-linux-armhf.so.3,libc.so.6} guest/diag/
readelf -d guest/diag/strace |grep NEEDED
pkg=n/net-tools/net-tools_2.10-0.1+deb12u2_armhf.deb
echo "https://deb.debian.org/debian/pool/main/$pkg"
curl -q -fSsL --max-time 60 --retry 1 "https://deb.debian.org/debian/pool/main/$pkg" -o diag/net-tools.deb
sha256sum diag/net-tools.deb
dpkg-deb -x diag/net-tools.deb diag
cp diag/bin/netstat guest/diag/
readelf -d guest/diag/netstat | grep NEEDED
