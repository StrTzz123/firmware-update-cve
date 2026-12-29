#!/usr/bin/env bash
set -euo pipefail
cd "$WORK"
curl -q -fLsS --retry 2 --max-time 90 -o flex.deb https://deb.debian.org/debian/pool/main/f/flex/flex_2.6.4-8.2_amd64.deb
curl -q -fLsS --retry 2 --max-time 360 -o linux-6.1.100.tar.xz https://mirrors.tuna.tsinghua.edu.cn/kernel/v6.x/linux-6.1.100.tar.xz
curl -q -fLsS --retry 2 --max-time 45 -o kernel-checksums https://cdn.kernel.org/pub/linux/kernel/v6.x/sha256sums.asc
grep ' linux-6.1.100.tar.xz$' kernel-checksums | sha256sum -c -
sha256sum -c "$OUT/build-inputs.sha256"
