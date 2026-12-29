#!/usr/bin/env python3
"""Optional searchable rendering. The original console.log remains byte-for-byte intact."""
import re
from pathlib import Path
folder=Path(__file__).resolve().parent
for log in [folder/'console.log',*folder.glob('replay-*/console.log')]:
    data=log.read_bytes()
    normalized=re.sub(rb'\x1b(?:\[[0-?]*[ -/]*[@-~]|[78])',b'',data)
    with (log.parent/'console-readable.txt').open('w',encoding='utf-8') as dest:
        for n,line in enumerate(normalized.split(b'\n'),1):
            line=re.sub(rb'[\x00-\x08\x0b-\x1f\x7f]',b'',line)
            dest.write(f"{n:4d}  {line.decode('utf-8','replace').rstrip()}\n")
