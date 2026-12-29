#!/usr/bin/env bash
set -euo pipefail
source out/qt242/env.sh
HOME="$LAB/_work/qt242/home" 7z x -y -o_work/qt242/unpack sample.fw >out/qt242/extract.log 2>&1
for gz in "$TREE"/IPQAM_QT242/*.gz; do gzip -dc "$gz" > "${gz%.gz}"; done
{
  cat out/qt242/inputs.txt out/qt242/zip-list.txt
  echo '== extracted, including expanded gzip bodies =='
  (cd _work/qt242/unpack && find . -printf '%y %s %p\n' | sort && find . -type f -exec file -- {} + && find . -type f -exec sha256sum -- {} +)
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
} >out/qt242/layout.txt 2>&1
