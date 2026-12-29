#!/usr/bin/env bash
set -euo pipefail
source out/env.sh
HOME="$LAB/_work/home" 7z x -y -o_work/unpack sample.fw >out/extract.log 2>&1
for gz in "$TREE"/IPQAM_QT242/*.gz; do gzip -dc "$gz" > "${gz%.gz}"; done
{
  cat out/inputs.txt out/zip-list.txt
  echo '== extracted, including expanded gzip bodies =='
  (cd _work/unpack && find . -printf '%y %s %p\n' | sort && find . -type f -exec file -- {} + && find . -type f -exec sha256sum -- {} +)
  echo '== compare ROM copies =='
  cmp "$ROM" "$PKG/vxworks file/vxWorks_romCompress.bin" && echo identical
  for f in "$APP" "$ROM"; do
    echo "== $f =="
    file "$f"
    readelf -h "$f" || echo "readelf -h exit=$?"
    od -Ax -tx1z -N 256 "$f"
  done
  readelf -A "$APP" || :
  readelf -W -S "$APP" | head -60 || :
} >out/layout.txt 2>&1
