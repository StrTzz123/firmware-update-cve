#!/bin/bash
set -euo pipefail
cd "$LAB/_work"
mkdir -p deb runtime
while read -r hash name url; do
  if ! test -f "deb/$name"; then
    curl -q -fsSL --retry 2 --max-time 100 "$url" -o "deb/$name"
  fi
  echo "$hash  deb/$name" | sha256sum -c -
  dpkg-deb -f "deb/$name" Package Version Architecture
  dpkg-deb -x "deb/$name" runtime
done < "$LAB/out/armhf-packages.txt"
