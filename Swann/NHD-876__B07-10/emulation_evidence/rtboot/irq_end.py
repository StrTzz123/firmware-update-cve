from pathlib import Path
import struct,sys,re,os
d=(Path(os.environ['OUT'])/sys.argv[1]/'monitor.log').read_text()
t=d.split('> xp/840wx 0xa02d3a68\n')[-1].split('\n\n')[0]
data=b''.join(struct.pack('<I',int(v,16)) for v in re.findall('0x([0-9a-f]{8})',t))
for i in range(0,len(data)-27,28):
    fn,p,name,calls=struct.unpack_from('<II16sI',data,i)
    if fn!=0xa00130a0: print(i//28,hex(fn),hex(p),name.split(b'\0')[0],calls)

