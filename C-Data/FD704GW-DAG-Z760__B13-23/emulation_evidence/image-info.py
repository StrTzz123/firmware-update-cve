from pathlib import Path
import os, struct, zlib, re
fw=Path('sample.fw').read_bytes()
w=Path(os.environ['W'])
header=fw[480:544]
magic, hcrc, stamp, count, load, entry, crc = struct.unpack_from('>7I', header)
kernel=fw[544:544+count]
print('Magic %08x block length %d load 0x%x entry 0x%x'%(magic,count,load,entry))
print('uImage header CRC32: %08x actual %08x'%(hcrc,zlib.crc32(header[:4]+bytes(4)+header[8:])))
print('uImage data CRC32: %08x actual %08x'%(crc,zlib.crc32(kernel)))
assert magic==0x27051956 and len(kernel)==count and zlib.crc32(kernel)==crc
(w/'kernel-with-dtb').write_bytes(kernel)
dtboff=3836800
assert fw[dtboff:dtboff+4]==bytes.fromhex('d00dfeed')
print('zImage header magic/start/end:', *[hex(x) for x in struct.unpack_from('<III',kernel,36)])
(w/'zImage').write_bytes(fw[544:dtboff])
(w/'board.dtb').write_bytes(fw[dtboff:544+count])
dec=zlib.decompressobj(31)
raw=dec.decompress(fw[26804:dtboff],64*1024*1024)
print('Inner kernel:',re.findall(rb'Linux version [ -~]{1,250}',raw)[:1])
print('UBI count at 128 KiB intervals from 3842992:',sum(fw[k:k+4]==b'UBI#' for k in range(3842992,len(fw),131072)))
