# Build a second forged RTX830 container: wipe the 'CANZ3' magic and the 35-byte opaque header blob
# (bytes 0x24..0x4b), keep every other byte of the vendor file. No key, no secret needed.
# usage: python3 -I forge_blob0.py <vendor.container> <out.container>
import sys, hashlib
from pathlib import Path
o = Path(sys.argv[1]).read_bytes()
b = bytearray(o)
print('orig  header[0x20:0x50] =', bytes(b[0x20:0x50]).hex(' '))
b[0x24:0x4c] = b'\x00' * 0x28
print('patch header[0x20:0x50] =', bytes(b[0x20:0x50]).hex(' '))
print('differing bytes:', sum(x != y for x, y in zip(o, b)), 'of', len(o), '; size', len(b))
Path(sys.argv[2]).write_bytes(bytes(b))
print('sha256 blob0 container:', hashlib.sha256(bytes(b)).hexdigest())
