#!/usr/bin/env bash
set -euo pipefail
cd "$RUN"
sha256sum -c "$O/sample.sha256"
7z l sample.fw > "$O/archive.txt"
7z x -o"$W/pkg" sample.fw >"$O/unpack.log"
( cd "$W/pkg"; file *; cat MD5SUMS; md5sum -c MD5SUMS; head -c 256 *.img | od -Ax -tx1z ) >"$O/package.txt"
HOME="$W" binwalk "$W"/pkg/*.img >"$O/binwalk.txt" 2>&1
"$PY" - <<'PY' >"$O/kernel-info.txt"
import os,struct,gzip,zlib
from pathlib import Path
w,o=map(lambda x:Path(os.environ[x]),('W','O'))
b=next((w/'pkg').glob('*.img')).read_bytes()
assert b[16:20]==bytes.fromhex("d00dfeed") and b[0xe8:0xeb]==b'\x1f\x8b\x08'
n=struct.unpack_from('>I',b,0xe0)[0]
k=gzip.decompress(b[0xe8:0xe8+n])
assert k[56:60]==b'ARMd'
print('FIT offset 16; kernel gzip offset 232, length',n,'expanded',len(k))
print(k[k.index(b'Linux version '):].split(b'\0',1)[0].decode())
(w/'Image').write_bytes(k)
(o/'kernel.config').write_bytes(zlib.decompress(k[k.index(b'IKCFG_ST')+8:],31))
p=k.index(b'\x1f\x8b\x08',k.index(b'IKCFG_ST')+11)
d=zlib.decompressobj(31)
c=d.decompress(k[p:])
assert d.eof and c[:6]==b'070701'
print('Image initramfs gzip offset',p,'length',len(k)-p-len(d.unused_data),'newc bytes',len(c))
(w/'initramfs.cpio').write_bytes(c)
PY
cpio -itv --quiet <"$W/initramfs.cpio" >"$W/cpio.lst"
