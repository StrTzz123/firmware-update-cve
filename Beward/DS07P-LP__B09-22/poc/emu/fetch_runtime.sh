#!/bin/bash
# Download the Debian armel runtime used by the B09-22 lab guest and unpack it with dpkg-deb -x (nothing is
# installed on the host).  The 5 packages and their SHA-256 are the ones of the Codex emulation run; they are
# taken from ../../emulation_evidence/packages.urls and packages.sha256 (no retyping).
# Usage: fetch_runtime.sh <download dir> <unpack dir>
set -euo pipefail
pkg=$1
deb=$2
ev="$(cd "$(dirname "$0")/../../emulation_evidence" && pwd)"
mkdir -p "$pkg" "$deb"
sed -E 's#^([0-9a-f]{64})  .*/([^/]+)$#\1  \2#' "$ev/packages.sha256" >"$pkg/packages.sha256"
cp "$ev/packages.urls" "$pkg/packages.urls"
[[ $(wc -l <"$pkg/packages.urls") -eq 5 && $(wc -l <"$pkg/packages.sha256") -eq 5 ]]
while read -r line; do grep -q -E '^[0-9a-f]{64}  [^/]+$' <<<"$line"; done <"$pkg/packages.sha256"
while read -r url; do
  f="$pkg/${url##*/}"
  if ! (cd "$pkg" && sha256sum -c --quiet packages.sha256); then
    echo "$url"
    curl -q -fLsS --retry 2 --max-time 60 -o "$f" "$url"
  fi
done <"$pkg/packages.urls"
(cd "$pkg" && sha256sum -c packages.sha256)
for f in "$pkg"/*.deb; do dpkg-deb -x "$f" "$deb"; done
echo "runtime unpacked to $deb"
