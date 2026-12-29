from pathlib import Path
import struct,os,sys,re,bisect,zlib
from capstone import *
base=0x20181000
rom=Path(os.environ["ROM"]).read_bytes()
z=zlib.decompressobj()
ram=z.decompress(rom[0x3045:],16<<20)
assert z.eof and len(ram)==1104104
Path('_work/qt242/ram.bin').write_bytes(ram)
def word(data,off):return struct.unpack_from('<I',data,off)[0]
syms={}
for i in range(0,len(ram)-16,16):
 p,v,t,n=struct.unpack_from('<4I',ram,i)
 if base <=p<base+len(ram) and base<=v<0x21000000 and t in [5<<16,7<<16,9<<16]:
  s=ram[p-base:p-base+90].split(b'\0')[0]
  if re.fullmatch(rb'[a-zA-Z0-9_.$]+',s):syms[s.decode()]=v
byaddr={v:k for k,v in syms.items()}
addrs=sorted(byaddr)
def label(x):
 j=bisect.bisect_right(addrs,x)-1
 if j<0:return ''
 a=addrs[j]
 return byaddr[a]+('+'+hex(x-a) if x>a else '')
def show(x,length):
 data,off=(ram,base) if x>=base else (rom,0x20000000)
 for i in Cs(CS_ARCH_ARM,CS_MODE_ARM).disasm(data[x-off:x-off+length],x):
  s=''
  if i.mnemonic.startswith('ldr') and '[pc,' in i.op_str:
   a=i.address+8+int(i.op_str.split('#')[-1][:-1],0)
   if 0<=a-off<len(data)-4:s='; '+hex(word(data,a-off))
  if i.mnemonic.startswith('b') and i.op_str.startswith('#0x20'):s='; '+label(int(i.op_str[1:],0))
  if i.address in byaddr:print(byaddr[i.address])
  print('%08x  %-7s'%(i.address,i.mnemonic),i.op_str,s)
if __name__=='__main__':
 for item in sys.argv[1:]:
  if item.startswith('match='):
   for v,k in sorted(byaddr.items()):
    if re.search(item[6:],k,re.I):print('%08x'%v,k)
  elif item.startswith('trace='):
   seen=set()
   for ln in Path(item[6:]).read_text(errors="replace").splitlines():
    if not ln.startswith('0x'):continue
    addr=int(ln.split(':')[0],16)
    if addr in byaddr and addr not in seen:
     print(hex(addr),label(addr));seen.add(addr)
  elif item.startswith('label='):print(item[6:],label(int(item[6:],16)))
  else:
   k,_,n=item.partition(':')
   if k in syms:v=syms[k]
   else:v=int(k,16)
   show(v,int(n or '80',16))
