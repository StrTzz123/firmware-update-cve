#!/usr/bin/env bash
set -euo pipefail
cd "$BASE"
sha256sum sample.fw > "$OUT/sample.sha256"
7z x -o_work/zip sample.fw > "$OUT/extract.log"
b=_work/zip/SZXG-0008IM-HC_v11025/SZXG0008IMHC_v11025.bix
binwalk "$b" > "$OUT/binwalk.txt"
tail -c +65 "$b" | xz --format=lzma -dc > _work/kernel.bin
binwalk _work/kernel.bin > "$OUT/binwalk-kernel.txt"
"$PY" - <<'PY'
from pathlib import Path
import zlib
b=Path('_work/kernel.bin').read_bytes()
z=zlib.decompressobj(31)
data=z.decompress(b[0x4872d8:])
assert z.eof and data.startswith(b'070701') and len(data)==9050624
Path('_work/initrd.raw').write_bytes(data)
PY
cpio -itv < _work/initrd.raw > "$OUT/initramfs-list.txt"
mkdir -p _work/rootfs
cd _work/rootfs
cpio -idmu --no-absolute-filenames --no-preserve-owner --nonmatching 'dev/*' < ../initrd.raw 2>> "$OUT/extract.log"
for n in sqfs modsqfs; do
  unsquashfs -p 2 -f -d "$n" "$n.img" >> "$OUT/extract.log" 2>&1
done
