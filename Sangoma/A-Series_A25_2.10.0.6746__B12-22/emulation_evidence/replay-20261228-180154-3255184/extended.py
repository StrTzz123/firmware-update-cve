"""Diagnostic trial: larger guest TTY queue, otherwise same flash model and sample as flash-watch."""
import os,hashlib
from pathlib import Path
W=Path(os.environ['W'])
d=bytearray((W/'flash-test.bin').read_bytes())
assert d[0xaa28:0xaa2c]==bytes.fromhex('24074000')
d[0xaa28:0xaa2c]=bytes.fromhex('3407ffff') # ori a3,zero,65535
(W/'extended.bin').write_bytes(d)
print('0x8000ea28 24074000 -> 3407ffff, TTY output capacity 65535; extended.bin',hashlib.sha256(d).hexdigest())
