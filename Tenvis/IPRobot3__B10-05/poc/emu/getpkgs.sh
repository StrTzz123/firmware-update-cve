#!/usr/bin/env bash
# Fetch the Debian 12 armel runtime pieces needed by the vendor ELFs (soft-float EABI5, the ABI of the
# firmware interpreter /lib/ld-linux.so.3) plus a static armel busybox.  Run inside emu/.
# Nothing is installed on the host: the .deb files are only unpacked into emu/runtime/.
set -u
mkdir -p debs runtime
while read -r url; do
    dst="debs/${url##*/}"
    if ! test -s "$dst"; then
        curl -q -fSsL --max-time 90 --retry 1 "$url" -o "$dst.tmp" && mv "$dst.tmp" "$dst" || { echo "FAILED $url"; exit 1; }
    fi
    test "$(dpkg-deb -f "$dst" Architecture)" = armel
    dpkg-deb -x "$dst" runtime
done <<'URLS'
https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armel.deb
https://deb.debian.org/debian/pool/main/g/glibc/libc6_2.36-9+deb12u14_armel.deb
https://deb.debian.org/debian/pool/main/g/gcc-12/libgcc-s1_12.2.0-14+deb12u1_armel.deb
https://archive.debian.org/debian/pool/main/o/openssl/libssl1.0.0_1.0.1t-1+deb8u8_armel.deb
URLS
sha256sum debs/*.deb
