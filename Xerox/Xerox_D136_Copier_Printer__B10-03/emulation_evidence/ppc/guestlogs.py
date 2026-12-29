#!/usr/bin/env python3
"""Preserve only OS exception logs and selected boot diagnostics from QMP snapshots."""
import re, sys, hashlib
from pathlib import Path
base=Path('_work/ppc')
case=sys.argv[1]
dest=Path('out/ppc')/case
for path in sorted(base.glob(case+'-*-0.ram')):
    if path.name.rsplit('-',2)[0]!=case:continue
    stamp=path.name.split('-')[-2]
    data=path.read_bytes()
    low=data[0x4300:].split(b'\0',1)[0]
    if b'Exception current instruction' in low:
        (dest/f'exceptions-{stamp}s.log').write_bytes(low)
        print(case,stamp,'low-memory exception buffer',hex(0x4300),len(low),'bytes',hashlib.sha256(low).hexdigest())
        print('first:',low[:205])
    more=base/(case+'-'+stamp+'-1f000000.ram')
    if not more.exists():continue
    high=more.read_bytes()
    offset=high.find(b'excArchLib.c\x00',0xff0000)
    if offset>=0:
        end=high.find(b'\0\0',offset)
        if end>offset:
            block=high[offset:end]
            print(case,stamp,'exception record',hex(0x1f000000+offset),len(block),'bytes',hashlib.sha256(block).hexdigest())
            (dest/f'edr-{stamp}s.bin').write_bytes(block)
            (dest/f'edr-{stamp}s.txt').write_bytes(block.replace(b'\x00',b'\n'))
    print('Selected task and device name strings. These alone do not establish live services.')
    for file in sorted(base.glob(case+'-'+stamp+'-*.ram')):
        addr=int(file.stem.split('-')[-1],16)
        for m in re.finditer(rb'(?<![ -~])(?:tRootTask|tNetTask|tShell|tHttp\w{0,12}|gei[0-9]|/tyCo/[0-9]|edrErrorLog|tExcTask|tLogTask|tWdbTask)\0',file.read_bytes()):
            print(hex(addr+m.start()),m.group()[:-1].decode())
