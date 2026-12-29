#!/bin/bash
set -euo pipefail
cd "$B"
mkdir -p _work/debs _work/base
urls=(
 https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armel.deb
 https://deb.debian.org/debian/pool/main/g/glibc/libc6_2.36-9+deb12u14_armel.deb
 https://deb.debian.org/debian/pool/main/g/gcc-12/libgcc-s1_12.2.0-14+deb12u1_armel.deb
 https://archive.debian.org/debian/pool/main/o/openssl/libssl1.0.0_1.0.2l-1~bpo8+1_armel.deb
)
printf '%s\n' "${urls[@]}" >out/package-urls.txt
pids=()
for url in "${urls[@]}"; do
  curl -q -fSsL --retry 2 --connect-timeout 12 --max-time 70 -o "_work/debs/${url##*/}" "$url" &
  pids+=("$!")
done
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=$?; done
[ "$status" = 0 ] || exit "$status"
sha256sum _work/debs/*.deb > out/packages.sha256
for f in _work/debs/*.deb; do
  dpkg-deb -f "$f" Package Version Architecture
  dpkg-deb -x "$f" _work/base
done

