#!/usr/bin/env bash
set -eu
"$PY" - <<'PY' >out/rom.txt
from pathlib import Path
import struct
d=Path('_work/920U/fw920U.rom').read_bytes()
for i in range(0x20,0x200-29,30):
    off,n,name=struct.unpack_from('>II22s',d,i)
    name=name.rstrip(b'\0').decode()
    if not name: break
    print(f'{name:23} offset={off*2:10} length={n*2:10}')
    assert off*2+n*2 <= len(d)
    if name == 'rootfs_dspg.bin':
        base=off*2+512
        fs=d[base:2*(off+n)]
        assert base==6898460 and len(fs)==251*126976 and fs[:4]==bytes.fromhex('31181006')
        print('UBIFS offset',base,'length',len(fs))
        Path('_work/root.ubifs').write_bytes(fs)
PY
ubireader_extract_files -o _work/rootfs _work/root.ubifs >>out/unpack.log 2>&1
