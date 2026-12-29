#!/usr/bin/env bash
# Run from the lab. Extract an upstream Debian kernel package locally, without installing anything.
set -euo pipefail
k=4.19.0-21-4kc-malta
url="https://archive.debian.org/debian/pool/main/l/linux/linux-image-${k}_4.19.249-2_mips.deb"
echo "$url"
if [[ -n "${MALTA_DEB:-}" ]]; then cp -- "$MALTA_DEB" _work/malta.deb; else curl -q -fSs --max-time 140 --retry 2 "$url" -o _work/malta.deb; fi
sha256sum _work/malta.deb
echo "2866a3f2bd33f43b3619cd10b60a9f730c3dd4384db65ab042feb1c8a521ecfb  _work/malta.deb" | sha256sum -c -
dpkg-deb -f _work/malta.deb Package Architecture Version
dpkg-deb -x _work/malta.deb _work/malta
for f in "$HOME/datasets/kernels/mipseb/vmlinux-$k" "_work/malta/boot/vmlinux-$k"; do sha256sum "$f"; done
cmp "$HOME/datasets/kernels/mipseb/vmlinux-$k" "_work/malta/boot/vmlinux-$k"
echo "Matched the local kernel byte for byte."
