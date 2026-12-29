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
# Match the initial full/ archive. These staging files are never loaded by mtd-boot.
cp "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko Dagger/lab/
cp "$BASE/out/mtd-boot" Dagger/lab-init
cp Dagger/lab-init Dagger/init
cp "$BASE/out/observe-auto" Dagger/lab/observe
chmod 755 Dagger/{init,lab-init,lab/observe}
(cd Dagger && find . -print0 | cpio --null -o --owner=0:0 -H newc) | gzip -1 > initrd.cpio.gz
