#!/usr/bin/env bash
set -eu
7z x -o_work/unzip sample.fw > "$O/extract.log"
F=_work/unzip/TEW-929DRU_v1.0.0.15.bin
binwalk "$F" > "$O/binwalk.txt" 2>&1
# UBI in FIT, 320 PEBs of 128 KiB. Check EC & VID offsets, read each volume by LEB.
python - "$F" > "$O/volumes.txt" <<'PY'
from pathlib import Path
import sys, struct, collections
src=Path(sys.argv[1]).read_bytes()
base=src.index(b'UBI#')
size=0x20000
vols=collections.defaultdict(dict)
names={}
for i in range(320):
    p=base+size*i
    b=src[p:p+size]
    assert b[:4]==b'UBI#'
    vid,data=struct.unpack_from('>II',b,16)
    assert (vid,data)==(2048,4096) and b[vid:vid+4]==b'UBI!'
    v,n=struct.unpack_from('>II',b,vid+8)
    if v==0x7fffefff:
        for idx,name in enumerate(['kernel','wifi_fw','bt_fw','ubi_rootfs','rootfs_data']):
            j=data+172*idx
            assert b[j+16:j+144].split(b'\x00')[0].decode()==name
            names[idx]=name
        continue
    assert n not in vols[v] and v in names
    if not n: print('vol',v,names[v],'PEB',i,'first payload offset',p+data)
    length=struct.unpack_from('>I',b,vid+20)[0] if b[vid+5]==2 else size-data
    vols[v][n]=b[data:data+length]
print('UBI offset',base,'block size',size,'VID',vid,'data',data)
for idx,name in names.items():
    buffers=vols[idx]
    out=b''.join(buffers[j] for j in range(len(buffers)))
    print(idx,name,len(buffers),'LEBs',len(out),'bytes')
    if out: Path('_work/'+name+'.img').write_bytes(out)
PY
unsquashfs -s _work/ubi_rootfs.img >> "$O/volumes.txt" 2>"$O/squashfs-stat.err"
unsquashfs -processors 4 -no-progress -d _work/rootfs _work/ubi_rootfs.img >> "$O/extract.log" 2>&1 || { code=$?; echo "unsquashfs rc=$code" >> "$O/extract.log"; test "$code" = 2; }
