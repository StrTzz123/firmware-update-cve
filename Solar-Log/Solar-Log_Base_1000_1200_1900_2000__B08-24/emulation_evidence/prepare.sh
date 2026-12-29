#!/usr/bin/env bash
set -euo pipefail
cd "$BASE"
sha256sum -c out/sample.sha256
{
  date -Is
  hostname
  file sample.fw
  python - <<'PY'
from pathlib import Path
import zlib,struct,hashlib
d=zlib.decompressobj(31)
a=d.decompress(Path('sample.fw').read_bytes())
assert d.eof
print("gzip member uncompressed bytes",len(a),"trailing bytes",len(d.unused_data))
pos=0
while pos<len(a):
    n=a[pos]
    name=a[pos+1:pos+1+n].rstrip(b'\0').decode('ascii')
    pos+=n+1
    size=struct.unpack_from('<I',a,pos)[0]
    pos+=4
    print(f'{name}  offset={pos}  bytes={size}')
    assert pos+size<=len(a)
    if name in ('b:/temp/root.ubifs','b:/temp/slcore.ubifs'):
        # File container byte encoding, applied only to the two filesystem entries.
        fs=a[pos:pos+size].translate(bytes(i^0xd3 for i in range(256)))
        assert fs.startswith(b'\x31\x18\x10\x06')
        Path('_work',Path(name).name).write_bytes(fs)
        print('  image sha256', hashlib.sha256(fs).hexdigest())
    pos+=size
assert pos==len(a)
PY
  for part in root slcore; do
    file "_work/$part.ubifs"
    ubireader_extract_files -o "_work/$part" "_work/$part.ubifs"
  done
} >out/extract.log 2>&1
python out/metadata.py >>out/extract.log
bash out/layout.sh
