from pathlib import Path
import os,hashlib,struct
W=Path(os.environ['W'])
img=bytearray((W/'image.bin').read_bytes())
assert hashlib.sha256(img).hexdigest()=='aff91c3b7a504540cec3160b0d0e26b3cc4c53a92862585e493ce8e49c542d40'
def replace(va,expected,new,desc):
    ifa=va-0x80004000
    assert struct.unpack_from('>I',img,ifa)[0]==expected
    print(f'{va:#x}: {expected:08x} -> {new:08x}   {desc}')
    struct.pack_into('>I',img,ifa,new)
replace(0x8001293c,0x3c01bafe,0x3c01a1fe,'test RAM for SPI status write [0xc02]')
replace(0x80012958,0x3c02bafe,0x3c02a1fe,'test RAM for SPI status read [0xc02]')
replace(0x8000ea28,0x24070200,0x24074000,'TTY output queue size 512 -> 16384 because Malta does not drain the BCM UART')
(W/'diagnostic.bin').write_bytes(img)
print('diagnostic image sha256',hashlib.sha256(img).hexdigest())
