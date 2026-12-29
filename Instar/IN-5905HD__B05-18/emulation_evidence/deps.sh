#!/usr/bin/env bash
set -eu
mkdir -p _work/{deb,libs}
while read -r url; do
    file=_work/deb/${url##*/}
    echo "$url"
    if [ ! -s "$file" ]; then
        curl -q -fsSL --retry 2 --max-time 75 -o "$file.part" "$url"
        mv "$file.part" "$file"
    fi
done < out/packages.urls
if [ -s out/packages.sha256 ]; then
    sha256sum -c out/packages.sha256
else
    sha256sum _work/deb/*.deb >out/packages.sha256
fi
for p in _work/deb/*.deb; do
    dpkg-deb -f "$p" Package Version Architecture
    dpkg-deb -x "$p" _work/libs
done
