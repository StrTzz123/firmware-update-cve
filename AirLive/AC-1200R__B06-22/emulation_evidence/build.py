#!/usr/bin/env python3
"""Make a root-owned initramfs directly from the restored tree, including the original /init."""
from pathlib import Path
import os, gzip, stat, sys
work = Path("_work")
root = work / "rootfs"
mods = Path.home()/"datasets/kernels/malta_419_modules"
seq = 0
def record(name, mode, data=b"", dev=(0,0)):
    global seq
    seq += 1
    name = os.fsencode(name)+b"\0"
    fields = [seq,mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,len(data),0,0,*dev,len(name),0]
    head = b"070701"+b"".join(b"%08x"%i for i in fields)+name
    fp.write(head+b"\0"*(-len(head)%4)+data+b"\0"*(-len(data)%4))
with gzip.open(work/"firmware.cpio.gz","wb",compresslevel=3) as fp:
    for p in sorted(root.rglob("*")):
        mode = p.lstat().st_mode
        data = os.fsencode(os.readlink(p)) if stat.S_ISLNK(mode) else (p.read_bytes() if stat.S_ISREG(mode) else b"")
        record(str(p.relative_to(root)),mode,data)
    record("dev/console",stat.S_IFCHR|0o666,dev=(5,1))
    record("dev/null",stat.S_IFCHR|0o666,dev=(1,3))
    record("dev/ttyS1",stat.S_IFCHR|0o600,dev=(4,65))
    for name in ("sys","lab"):
        record(name,stat.S_IFDIR|0o755)
    for name in ("mii.ko","pcnet32.ko"):
        record("lab/"+name,stat.S_IFREG|0o644,(mods/name).read_bytes())
    for name in ("start","observe",*sys.argv[1:]):
        record("lab/"+name,stat.S_IFREG|0o755,(Path(os.getenv("B06_RESULTS","out"))/name).read_bytes())
    record("TRAILER!!!",0)
print("newc entries including trailer:",seq)
