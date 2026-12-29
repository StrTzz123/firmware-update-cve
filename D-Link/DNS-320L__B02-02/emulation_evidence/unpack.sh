#!/usr/bin/env bash
set -eu
sha256sum sample.fw > out/sample.before.sha256
7z l sample.fw > out/archive.log
7z x -y -o_work/zip sample.fw >> out/archive.log
f=$(echo _work/zip/DLINK*)
file "$f"
od -Ax -tx1z -N 384 "$f"
python - "$f" <<'PY'
import sys, pathlib,struct,zlib,gzip
d=pathlib.Path(sys.argv[1]).read_bytes()
a=struct.unpack_from('<8I',d)
for i,label in enumerate(['kernel','ramdisk','volume','extra']):
 off,size=a[2*i:2*i+2]
 p=d[off:off+size]
 print(label,'offset',off,'size',size,repr(p[:64]))
 assert len(p)==size
 if i<2:
  p=p[:64+struct.unpack_from(">I",p,12)[0]]
  assert zlib.crc32(p[64:])==struct.unpack_from('>I',p,24)[0]
  p=p[64:]
 if i in (1,3):
  p=zlib.decompress(p,31)
 pathlib.Path('_work/'+label).write_bytes(p)
PY
file _work/{kernel,ramdisk,volume,extra}
dd if=_work/volume of=_work/root.sqfs bs=2048 skip=1 status=none
unsquashfs -s _work/root.sqfs
tar tvf _work/extra > out/extra.list
mkdir -p _work/ram
debugfs -R 'rdump / _work/ram' _work/ramdisk >out/ramdisk.log 2>&1
python out/read_sq.py >out/squashfs.log 2>&1
mkdir -p _work/factory
tar --no-same-owner -xf _work/extra -C _work/factory
