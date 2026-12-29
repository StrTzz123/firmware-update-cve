#!/usr/bin/env python3
"""Only create a disposable user-space representation of MTD1 in this guest."""
from pathlib import Path
import struct,zlib
d=next(Path('_work').glob('PX-*.bin')).read_bytes()
assert d[0x40130:0x4013e]==b'LARA partition'
e=d[0x3f930:0x40130]
assert len(e)==2048 and struct.unpack('<I',e[:4])[0]==zlib.crc32(e[4:])
raw=e[4:].split(b'\0\0',1)[0]+b'\0'
keys=[v.split(b'=')[0] for v in raw.split(b'\0') if v]
print('U-Boot environment keys:',[k.decode('ascii') for k in keys])
assert not set(keys).intersection({b'model',b'ethaddr',b'serial#'})
# A sample profile from the list supported by the firmware. All IDs are for this VM.
extra=b'model=DPXR8-15\0ethaddr=52:54:00:13:02:01\0serial#=LABB13020001\0\0'
assert len(raw+extra)<=2044
body=(raw+extra).ljust(2044,b'\0')
# No executable bootloader. Simulate only the last 2 KiB of the 256 KiB MTD.
img=b'\xff'*(0x40000-2048)+struct.pack('<I',zlib.crc32(body))+body
Path('_work/stage/lab/mtd1').write_bytes(img)
print('RAM /dev/mtd1 bytes',len(img),'model=DPXR8-15 (synthetic)')
