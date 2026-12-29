#!/usr/bin/env bash
set -euo pipefail
cd "$W"
url="https://global.synologydownload.com/download/SRM/release/1.3.2/9366/SRM_RT6600ax_9366.pat"
curl -q -fsSL --max-time 40 'https://archive.synology.com/download/Os/SRM/1.3.2-9366' -o srmlist.html
grep -F "$url" srmlist.html
curl -q -fSLsS --max-time 360 --retry 1 --proto '=https' "$url" -o base.pat
sha256sum base.pat
stat -c %s base.pat
file base.pat
tar -tvf base.pat > "$O/base-contents.txt"
mkdir -p base
tar --no-same-owner -xf base.pat -C base
cd base
file ./*
cat VERSION
