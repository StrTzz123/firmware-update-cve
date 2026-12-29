#!/usr/bin/env python3
"""Assemble the B16-11 vendor rootfs (romfs -> /, user -> /usr, web -> /mnt/web,
custom -> /mnt/custom, logo -> /mnt/logo, as in /etc/init.d/rcS) and pack it as a
newc initramfs with a lab /init. Character devices are created in the archive only.
usage: build_vm.py <ex_dir> <lab_dir> <out.cpio.gz>
"""
import gzip, os, shutil, stat, subprocess, sys
from pathlib import Path

ex, lab, outp = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
root = outp.parent / "rootfs"
if root.exists():
    shutil.rmtree(root)
root.mkdir(parents=True)
subprocess.run(["cp", "-a", str(ex / "romfs") + "/.", str(root)], check=True)
for part, rel in (("user", "usr"), ("web", "mnt/web"), ("custom", "mnt/custom"), ("logo", "mnt/logo")):
    (root / rel).mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-a", str(ex / part) + "/.", str(root / rel)], check=True)
subprocess.run(["cp", "-a", str(lab) + "/.", str(root / "lab")], check=True)
# /proc stays unmounted in the guest: the lab /proc/mtd stand-in is what Sofia's FlashInit parses
(root / "proc").mkdir(exist_ok=True)
(root / "proc" / "mtd").write_bytes((lab / "mtd.txt").read_bytes())
(root / "lab" / "proc").mkdir(exist_ok=True)   # real procfs goes here, /proc/* are symlinks to it

nodes = {"dev/console": (5, 1), "dev/null": (1, 3), "dev/ttyAMA0": (204, 64), "dev/zero": (1, 5)}
n = 0
f = gzip.open(outp, "wb", compresslevel=2)


def emit(name, md, data=b"", maj=0, mi=0):
    global n
    n += 1
    fname = os.fsencode(name) + b"\0"
    fields = (n, md, 0, 0, 2 if stat.S_ISDIR(md) else 1, 0, len(data), 0, 0, maj, mi, len(fname), 0)
    header = b"070701" + b"".join(b"%08x" % v for v in fields) + fname
    f.write(header + b"\0" * (-len(header) % 4) + data + b"\0" * (-len(data) % 4))


for item in sorted(root.rglob("*")):
    name = str(item.relative_to(root))
    md = item.lstat().st_mode
    if stat.S_ISLNK(md):
        data = os.fsencode(os.readlink(item))
    elif stat.S_ISREG(md):
        data = item.read_bytes()
    else:
        assert stat.S_ISDIR(md), name
        data = b""
    emit(name, md, data)
emit("init", stat.S_IFREG | 0o755, (lab / "init").read_bytes())
for name, (maj, mi) in nodes.items():
    emit(name, stat.S_IFCHR | 0o666, b"", maj, mi)
emit("TRAILER!!!", 0)
f.close()
print("initramfs", outp, outp.stat().st_size, "bytes,", n - 1, "entries")
