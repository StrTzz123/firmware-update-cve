#!/usr/bin/env python3
from pathlib import Path
import sys,re
for name in sys.argv[1:]:
    p=Path(name)
    r=(p/'trace.log').read_bytes()
    assert len(r)==int((p/'trace.bytes').read_text()),'truncated'
    seq=re.findall(rb'R00=f0700000 R01=([0-9a-f]{8})[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*R15=a001a5c4',r)
    tx=bytes(int(v,16)&255 for v in seq)
    (p/'tx.bin').write_bytes(tx)
    print(name,len(tx),'bytes')
    print(tx[:1000].decode('utf8','replace'))

