"""Add console device and a self-contained diagnostic overlay to a copy of the embedded archive."""
import gzip,os,stat,sys
from pathlib import Path
w,out,k=map(lambda key:Path(os.environ[key]),('w','out','kernel'))
code=Path(__file__).resolve().parent
extra=bytearray()
def append(name,mode,data=b'',dev=(0,0)):
    name=name.encode()+b'\0'
    fields=[append.ino,mode,0,0,1,0,len(data),0,0,*dev,len(name),0]
    append.ino+=1
    extra.extend(b'070701'+b''.join(b'%08x'%n for n in fields)+name)
    extra.extend(bytes(-len(extra)%4))
    extra.extend(data)
    extra.extend(bytes(-len(extra)%4))
append.ino=50000
append('dev/console',stat.S_IFCHR|0o600,dev=(5,1))
append('lab',stat.S_IFDIR|0o755)
for name in ['mii.ko','pcnet32.ko']:
    append('lab/'+name,stat.S_IFREG|0o644,(k.parent/'modules'/name).read_bytes())
for name in ['init','observe']:
    f=code/('guest-'+name+'.sh')
    variant=code/(sys.argv[1]+'-'+name+'.sh')
    if variant.exists(): f=variant
    append('lab/'+name,stat.S_IFREG|0o755,f.read_bytes())
if sys.argv[1] not in ['vendor','direct']:
    for name in ['server.crt','server.key','dh1024.pem']:
        append('etc/storage/https/'+name,stat.S_IFREG|0o600,(w/name).read_bytes())
if sys.argv[1].startswith('ram'):
    append('lab/nvram-ram.so',stat.S_IFREG|0o755,(w/'nvram-ram.so').read_bytes())
if sys.argv[1].startswith('board'):
    for name in ['libshared-vendor.so','libshared.so']:
        append('lib/'+name,stat.S_IFREG|0o755,(w/name).read_bytes())
append('TRAILER!!!',0)
b=(w/'initramfs.cpio').read_bytes()
assert len(b)%4==0
(w/'vm.cpio.gz').write_bytes(gzip.compress(b+extra,compresslevel=2,mtime=0))
