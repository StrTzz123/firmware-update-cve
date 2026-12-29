#!/usr/bin/env bash
# Fetch the Debian armel runtime packages (busybox-static, glibc, libgcc, libssl1.0.0, strace), verify
# their SHA-256 and extract them.  Nothing is installed on the host.
# usage: deps.sh <workroot>      (expects <workroot>/out/packages.urls + packages.sha256; writes _work/deb, _work/libs)
set -euo pipefail
W=$1
cd "$W"
mkdir -p _work/deb _work/libs
while read -r url; do
    file=_work/deb/${url##*/}
    echo "$url"
    if [ ! -s "$file" ]; then
        curl -q -fsSL --retry 2 --max-time 75 -o "$file.part" "$url"
        mv "$file.part" "$file"
    fi
done < out/packages.urls
sha256sum -c out/packages.sha256
for p in _work/deb/*.deb; do
    dpkg-deb -f "$p" Package Version Architecture
    dpkg-deb -x "$p" _work/libs
done
echo DEPS_OK
