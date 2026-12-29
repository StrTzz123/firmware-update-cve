from pathlib import Path
import re, os
d=Path(os.environ['OUT'])/'io'
b=bytes(int(h,16) for h in re.findall(rb"memory_region_ops_write cpu 0 .*? addr 0x300 value (0x[\da-f]+) size 1 name 'io'", (d/'trace.log').read_bytes()))
(d/'uart-tx.bin').write_bytes(b)
