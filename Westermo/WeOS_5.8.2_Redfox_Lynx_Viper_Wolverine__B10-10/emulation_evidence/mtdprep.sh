#!/usr/bin/env bash
set -euo pipefail
cd "$BASE/_work"
python - <<'PY'
from pathlib import Path
fw=Path("upgrade/Dagger/Standard/WeOS-dagger-5.8.2.bin").read_bytes()
bb=Path("upgrade/Dagger/common/barebox-dagger-2017.12.0-4.bin").read_bytes()
assert len(fw)<=0x3800000 and len(bb)<=0xc0000
with open("flash.bin","wb") as f:
    for i in range(128): f.write(b"\xff"*1048576)
    for offset,blob in [(0,bb),(0x100000,fw),(0x3900000,fw)]:
        f.seek(offset)
        f.write(blob)
PY
sha256sum flash.bin >"$OUT/flash.sha256"
mkdir -p Dagger/lab
cp "$BASE/out/mtd-boot" Dagger/lab-init
cp Dagger/lab-init Dagger/init
cp "$BASE/out/observe-auto" Dagger/lab/observe
chmod 755 Dagger/{init,lab-init,lab/observe}
(cd Dagger
  # Keep only the bootstrap programs, their top-level libraries and the observer.
  # The vendor root filesystem comes entirely from Linux_main.
  {
    printf '%s\0' . dev proc sys tmp run mnt lab lab/observe init lab-init
    find bin sbin lib -maxdepth 1 \( ! -type d -o -name bin -o -name sbin -o -name lib \) -print0
  } | sort -zu | cpio --null -o --owner=0:0 -H newc
) | gzip -1 > initrd.cpio.gz
