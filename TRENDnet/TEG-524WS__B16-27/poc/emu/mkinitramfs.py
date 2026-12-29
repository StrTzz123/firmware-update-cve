#!/usr/bin/env python3
"""Build the lab initramfs for the B16-27 full-system run (newc cpio, gzip).

  mkinitramfs.py <squashfs.bin> <harness ISS.exe> <imgdir> <workdir> <out.cpio.gz>

The vendor rootfs (2.10.024, squashfs 3.1 big-endian) is extracted with the
unprivileged `unsquashfs` and repacked into a newc archive using the modes,
owners, symlink targets and device numbers from `unsquashfs -lln`, so no mknod
or chroot is needed on the host (layout of the recorded Codex run,
emulation_evidence/scripts/mkinitrd.py).  Two deliberate differences from the
vendor image, both listed on stdout:
  * usr/bin/ISS.exe is replaced by the entry-patch harness copy
  * /lab/<test images> are added
"""
import gzip
import os
import stat
import subprocess
import sys

sq, harness, imgdir, work, out = sys.argv[1:6]
os.makedirs(work, exist_ok=True)
root = os.path.join(work, "rootfs")

lst = subprocess.run(["unsquashfs", "-lln", sq], capture_output=True, text=True, check=True).stdout
if not os.path.isdir(os.path.join(root, "bin")):
    subprocess.run(["unsquashfs", "-n", "-no-progress", "-no-xattrs", "-d", root, sq],
                   capture_output=True)
# make our own extraction readable (some vendor directories are d---w----x)
for dp, dns, fns in os.walk(root):
    try:
        os.chmod(dp, os.stat(dp).st_mode | 0o700)
    except OSError:
        pass
    for fn in fns:
        p = os.path.join(dp, fn)
        try:
            if not os.path.islink(p):
                os.chmod(p, os.stat(p).st_mode | 0o600)
        except OSError:
            pass

types = {"-": stat.S_IFREG, "d": stat.S_IFDIR, "l": stat.S_IFLNK, "c": stat.S_IFCHR,
         "b": stat.S_IFBLK}
buf = bytearray()
entries = set()
ino = [0]


def pad():
    buf.extend(b"\0" * (-len(buf) % 4))


def add(name, mode, data=b"", major=0, minor=0, uid=0, gid=0):
    global ino
    assert name not in entries and ".." not in name.split("/") and not name.startswith("/")
    entries.add(name)
    ino[0] += 1
    s = os.fsencode(name) + b"\0"
    fields = [ino[0], mode, uid, gid, 2 if stat.S_ISDIR(mode) else 1, 0,
              len(data), 0, 0, major, minor, len(s), 0]
    buf.extend(b"070701" + b"".join(b"%08x" % i for i in fields) + s)
    pad()
    buf.extend(data)
    pad()


changed = []
for line in lst.splitlines():
    fields, sep, tail = line.partition(" squashfs-root")
    if not sep:
        continue
    path = tail[1:].split(" -> ")[0] if tail else "."
    perm, owner, *details = fields.split()
    uid, gid = map(int, owner.split("/"))
    t = perm[0]
    mode = types[t] | int("".join("0" if x == "-" else "1" for x in perm[1:]), 2)
    assert stat.filemode(mode) == perm, line
    major = minor = 0
    data = b""
    if t in "cb":
        major, minor = map(int, "".join(details[:-2]).split(","))
    elif t == "l":
        data = os.fsencode(tail.split(" -> ", 1)[1])
    elif t == "-":
        with open(os.path.join(root, path), "rb") as f:
            data = f.read()
        assert len(data) == int(details[0]), path
        if path == "usr/bin/ISS.exe":
            with open(harness, "rb") as f:
                data = f.read()
            mode = 0o100755
            changed.append("usr/bin/ISS.exe -> entry-patch harness copy (%d bytes)" % len(data))
    add(path, mode, data, major, minor, uid, gid)
print("vendor entries: %d" % len(entries))
add("lab", 0o40755)
for fn in sorted(os.listdir(imgdir)):
    if fn.endswith(".hex"):
        with open(os.path.join(imgdir, fn), "rb") as f:
            add("lab/" + fn, 0o100644, f.read())
        changed.append("lab/%s added" % fn)
add("TRAILER!!!", 0)
buf.extend(b"\0" * (-len(buf) % 512))
with open(out, "wb") as f:
    f.write(gzip.compress(bytes(buf), compresslevel=2, mtime=0))
for c in changed:
    print("lab change: " + c)
print("wrote %s (%d bytes cpio, %d entries)" % (out, len(buf), len(entries)))
