#!/usr/bin/env python3
# Keep original initramfs byte-for-byte. Append a second newc archive.
from pathlib import Path
import os,stat
w=Path(os.environ["W"])
out=Path(os.environ["OUT"])
kernel=Path(os.environ["KDIR"])
buf=bytearray((w/"original.cpio").read_bytes())
ino=20000
def add(name,mode,data=b'',dev=(0,0)):
    global ino
    ino+=1
    n=name.encode()+b'\0'
    vals=(ino,mode,0,0,1,0,len(data),0,1,*dev,len(n),0)
    buf.extend(b'070701'+b''.join(b'%08x'%i for i in vals)+n)
    buf.extend(bytes(-len(buf)%4))
    buf.extend(data)
    buf.extend(bytes(-len(buf)%4))
def regular(n,f,exe=False):
    add(n,stat.S_IFREG|(0o755 if exe else 0o644),f.read_bytes())
add("dev/console",stat.S_IFCHR|0o600,dev=(5,1))
add("dev/null",stat.S_IFCHR|0o666,dev=(1,3))
add("lab",stat.S_IFDIR|0o755)
regular("lab/check.sh",out/"guest.sh",True)
for mod in ("virtio_mmio","failover","net_failover","virtio_net"):
    regular("lab/"+mod+".ko",kernel/"modules"/(mod+".ko"))
regular("mnt/appmain",w/"parts/part4.elf",True)
regular("mnt/linuxcom",w/"parts/part3.elf",True)
for f in sorted((w/"res").rglob('*')):
    name="mnt/"+str(f.relative_to(w/"res"))
    if f.is_dir():
        add(name,stat.S_IFDIR|0o755)
    else:
        regular(name,f,name in ("mnt/usbkey","mnt/mplayer"))
add("TRAILER!!!",0)
buf.extend(bytes(-len(buf)%512))
(w/"guest.cpio").write_bytes(buf)
print("CPIO size",len(buf))
