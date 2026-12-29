#!/bin/bash
set -euo pipefail
python - <<'PY' >> "$out/header.txt"
from pathlib import Path
import lzma
s=Path('_work/linux.bin').read_bytes()
p=s.index(b'Linux version ')
print(s[p:s.index(b'\x00',p)].decode(errors='replace'))
i=0x38c0d8
d=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
b=d.decompress(s[i:],256*1024**2)
assert d.eof
print('nested LZMA offset=%#x compressed=%d uncompressed=%d first bytes=%s'%(i,len(s)-i-len(d.unused_data),len(b),repr(b[:10])))
Path('_work/initramfs.cpio').write_bytes(b)
PY
file "$w/initramfs.cpio"
cpio -itv --quiet < "$w/initramfs.cpio" > "$out/cpio-list.txt"
