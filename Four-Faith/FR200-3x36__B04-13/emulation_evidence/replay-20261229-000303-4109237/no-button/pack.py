#!/usr/bin/env python3
"""Create newc without host mknod or dereferencing vendor symlinks."""
import json,os,re,stat,sys
from pathlib import Path
out=Path(__file__).resolve().parent
work=Path(os.environ['LAB_BASE'])/'_work'
root=work/'rootfs'
lab=work/'lab'
mode=sys.argv[1]
data=(root/'etc/defaults.bin').read_bytes()
count=int.from_bytes(data[:4],'little')
pos=4
def field():
    global pos
    n=data[pos];pos+=1
    s=data[pos:pos+n].decode('ascii');pos+=n
    return s
rows=[(field(),field()) for i in range(count)]
assert pos==len(data)
assert rows[-1]==('','') and all(k for k,v in rows[:-1])
print("excluded final empty terminator",len(rows)-1)
kv=dict(rows[:-1])
print("defaults.bin records",count,"distinct",len(kv),"end",pos,"last record wins")
print({k:kv[k] for k in ('lan_ipaddr','lan_netmask','http_enable','http_lanport','https_enable')})
(lab/'seed.json').write_text(json.dumps({'FACTORY':kv}))
ino=0
def pad():
    f.write(b'\0'*(-f.tell()%4))
def put(path,md,blob=b'',maj=0,minor=0):
    global ino
    ino+=1
    name=os.fsencode(path)+b'\0'
    fields=[ino,md,0,0,2 if stat.S_ISDIR(md) else 1,0,len(blob),0,0,maj,minor,len(name),0]
    f.write(b'070701'+b''.join(('%08x'%n).encode() for n in fields)+name)
    pad();f.write(blob);pad()
def walk(base,prefix=''):
    for entry in sorted(base.iterdir()):
        name=prefix+entry.name
        md=entry.lstat().st_mode
        if stat.S_ISLNK(md): put(name,md,os.fsencode(os.readlink(entry)))
        elif stat.S_ISDIR(md):
            put(name,md);walk(entry,name+'/')
        elif stat.S_ISREG(md): put(name,md,entry.read_bytes())
        else: raise ValueError(name)
with (work/'guest.cpio').open('wb') as f:
    walk(root)
    devices=re.findall(r'^([cb])\S+\s+0/0\s+(\d+),\s*(\d+)\s+\S+\s+\S+\s+squashfs-root/(dev/\S+)$',(out/'layout.txt').read_text(),re.M)
    assert len(devices)==63
    for typ,maj,minor,path in devices:
        put(path,(stat.S_IFCHR if typ=='c' else stat.S_IFBLK)|0o644,b'',int(maj),int(minor))
    print('Restored device nodes',len(devices))
    put('dev/zero',stat.S_IFCHR|0o666,b'',1,5)
    put('dev/tty',stat.S_IFCHR|0o666,b'',5,0)
    put('lab',stat.S_IFDIR|0o700)
    walk(lab,'lab/')
    put('lab/early',stat.S_IFREG|0o700,(out/'early.sh').read_bytes())
    put('lab/observe',stat.S_IFREG|0o700,(out/'observe.sh').read_bytes())
    put('lab/mode',stat.S_IFREG|0o400,(mode+'\n').encode())
    put('TRAILER!!!',0)
    f.write(b'\0'*(-f.tell()%512))
    print("cpio bytes",f.tell())
