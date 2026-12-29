"""Build a temporary newc initramfs and an ELF container for the original uImage payload."""
import os, stat, struct, zlib, lzma, itertools, hashlib
from pathlib import Path
w,s,o=map(lambda k:Path(os.environ[k]), ('W','S','O'))
r=w/'rootfs'
rom=next((w/'pkg').glob('*/*.rom')).read_bytes()
u=rom[604428:2506868]
magic,hcrc,_,size,load,entry,dcrc=struct.unpack_from('>7I',u)
assert magic==0x27051956 and len(u)==size+64
assert zlib.crc32(u[:4]+bytes(4)+u[8:64])==hcrc and zlib.crc32(u[64:])==dcrc
payload=lzma.decompress(u[64:],format=lzma.FORMAT_ALONE,memlimit=128<<20)
assert load<=entry<load+len(payload)
# EM_MIPS ELF32-LE single PT_LOAD, using the addresses recorded by U-Boot.
elf=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\x01\x01\x01',2,8,1,entry,52,0,0x70001001,52,32,1,0,0,0)
elf+=struct.pack('<8I',1,4096,load,load,len(payload),len(payload),7,4096)
(w/'vendor.elf').write_bytes(elf.ljust(4096,b'\0')+payload)
print('uImage offset=604428 name=',u[32:64].strip(b'\0'), 'hcrc=OK dcrc=OK')
print('load=%#x entry=%#x compressed=%d uncompressed=%d'%(load,entry,size,len(payload)))
print('kernel payload sha256',hashlib.sha256(payload).hexdigest())
print('index.html sha256',hashlib.sha256((r/'app/resources/www/htdocs/index.html').read_bytes()).hexdigest())
serial=itertools.count(1)
with (w/'guest.cpio').open('wb') as f:
    def put(name,mode,body=b'',major=0,minor=0):
        name=os.fsencode(name)+b'\0'
        fields=(next(serial),mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,len(body),0,0,major,minor,len(name),0)
        f.write(b'070701'+b''.join(b'%08x'%n for n in fields)+name)
        f.write(bytes(-f.tell()%4))
        f.write(body)
        f.write(bytes(-f.tell()%4))
    for p in sorted(r.rglob('*')):
        name=p.relative_to(r).as_posix()
        if name=='dev/console': continue
        mode=p.lstat().st_mode
        if stat.S_ISREG(mode): b=p.read_bytes()
        elif stat.S_ISLNK(mode): b=os.fsencode(os.readlink(p))
        elif stat.S_ISDIR(mode): b=b''
        else: raise ValueError(name)
        put(name,mode,b)
    for name,a,b in [('console',5,1),('null',1,3),('ttyS1',4,65)]:
        put('dev/'+name,stat.S_IFCHR|0o600,b'',a,b)
    put('lab',stat.S_IFDIR|0o755)
    for name in ['mii.ko','pcnet32.ko']:
        put('lab/'+name,stat.S_IFREG|0o644,(Path(os.environ['MODULES'])/name).read_bytes())
    for name in ['start','observe']:
        put('lab/'+name,stat.S_IFREG|0o755,(s/('guest-'+name+'-ro.sh')).read_bytes())
    put('TRAILER!!!',0)
    f.write(bytes(-f.tell()%512))
    print('cpio bytes', f.tell())
