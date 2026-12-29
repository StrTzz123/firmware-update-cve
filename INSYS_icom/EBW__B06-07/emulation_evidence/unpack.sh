#!/usr/bin/env bash
set -euo pipefail
cd "$WORK"
sha256sum -c "$OUT/build-inputs.sha256"
mkdir -p toolchain
dpkg-deb -x flex.deb toolchain
date -Is
xz -dc linux-6.1.100.tar.xz | python "$OUT/linux_subset.py"
date -Is
echo DONE
