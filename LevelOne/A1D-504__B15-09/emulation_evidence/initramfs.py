#!/usr/bin/env python3
"""Create a guest-only newc image with modes from UBIFS. No privileged host operations."""
import gzip, os, sys, stat
from pathlib import Path
from ubireader.ubi import ubi
from ubireader.ubifs import ubifs, walk
from ubireader.ubi_io import ubi_file, leb_virtual_file
img, root, kernel, dest, variant = sys.argv[1:]
root = Path(root)
src = ubi_file(img, 131072, 0)
u = ubi(src)
vol = u.images[0].volumes["ubifs"]
fs = ubifs(leb_virtual_file(u, vol.get_blocks(u.blocks)))
inodes, bad = {}, []
walk.index(fs, fs.master_node.root_lnum, fs.master_node.root_offs, inodes, bad)
assert not bad, bad
records = {}
def visit(num, prefix):
    for de in inodes[num].get("dent", []):
        assert de.name not in ("", ".", "..") and "/" not in de.name
        p = prefix + de.name
        n = inodes[de.inum]["ino"]
        records[p] = n
        if stat.S_ISDIR(n.mode):
            visit(de.inum, p + "/")
visit(1, "")
src.close()
print("UBIFS entries:", len(records))
for p in ["bin/busybox", "etc/init.d/rcS", "etc/init.d/service", "usr/sbin/aistreamer"]:
    print(p, oct(records[p].mode))
out = Path(__file__).resolve().parent
f = gzip.open(dest, "wb", compresslevel=1)
seq = 0
def chunk(data):
    f.write(data)
    f.write(b"\0" * (-len(data) % 4))
def add(name, mode, data=b"", uid=0, gid=0, major=0, minor=0, mtime=0):
    global seq
    seq += 1
    name = os.fsencode(name) + b"\0"
    info = (seq,mode,uid,gid,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,major,minor,len(name),0)
    chunk(b"070701" + b"".join(b"%08x" % v for v in info) + name)
    chunk(data)
for name, ino in sorted(records.items()):
    src = root / name
    st = src.lstat()
    mode = ino.mode
    assert stat.S_IFMT(mode) == stat.S_IFMT(st.st_mode), name
    if stat.S_ISLNK(mode):
        data = os.fsencode(os.readlink(src))
    elif stat.S_ISREG(mode):
        data = src.read_bytes()
        assert len(data) == ino.size, name
    else:
        assert stat.S_ISDIR(mode), name
        data = b""
    add(name, mode, data, ino.uid, ino.gid, mtime=int(st.st_mtime))
add("dev/console", stat.S_IFCHR|0o600, major=5, minor=1)
add("dev/null", stat.S_IFCHR|0o666, major=1, minor=3)
add("lab", 0o040755)
for mod in ("virtio_mmio", "failover", "net_failover", "virtio_net"):
    add("lab/"+mod+".ko", 0o100644, (Path(kernel)/"modules"/(mod+".ko")).read_bytes())
if variant != "base":
    add("lab/virtio_console.ko", 0o100644, (Path(kernel)/"modules/virtio_console.ko").read_bytes())
suffix = "" if variant == "base" else ".confirm"
for script in ("labinit", "observe"):
    add("lab/"+script, 0o100755, (out/(script+suffix)).read_bytes())
add("TRAILER!!!",0)
f.close()
print("newc", variant, Path(dest).stat().st_size, "bytes (gzip)")

