#!/usr/bin/env bash
set -eu
mkdir -p _work/debs _work/runtime
while read -r url; do
    dst="_work/debs/${url##*/}"
    echo "$url"
    if ! test -s "$dst"; then
        curl -q -fSsL --max-time 70 --retry 2 "$url" -o "$dst.tmp"
        mv "$dst.tmp" "$dst"
    fi
    dpkg-deb -f "$dst" Package Version Architecture
    test "$(dpkg-deb -f "$dst" Architecture)" = armel
done <<'URLS'
https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armel.deb
https://deb.debian.org/debian/pool/main/g/glibc/libc6_2.36-9+deb12u14_armel.deb
https://deb.debian.org/debian/pool/main/g/gcc-12/libgcc-s1_12.2.0-14+deb12u1_armel.deb
https://archive.debian.org/debian/pool/main/o/openssl/libssl1.0.0_1.0.1t-1+deb8u8_armel.deb
https://deb.debian.org/debian/pool/main/s/strace/strace_6.1-0.1_armel.deb
URLS
if [ -s out/debs.sha256 ]; then
    sha256sum -c out/debs.sha256
else
    sha256sum _work/debs/*.deb >out/debs.sha256
fi
for f in _work/debs/*.deb; do dpkg-deb -x "$f" _work/runtime; done
