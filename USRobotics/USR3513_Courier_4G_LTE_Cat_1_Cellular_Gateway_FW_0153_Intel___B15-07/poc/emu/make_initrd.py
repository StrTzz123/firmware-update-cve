#!/usr/bin/env python3
"""Build the lab initramfs for the USR3513 guest.

The vendor initramfs (core-image-minimal-initramfs-quark.cpio.gz) is kept intact; the
archive is extended with /init-lab (the vendor /init plus a small block that installs a
transient observation unit in the new root's /run) and that unit's files. QEMU then boots
it with rdinit=/init-lab. Everything else (kernel, rootfs, web server, updater scripts) is
the unmodified vendor code.

usage: python3 -I make_initrd.py <vendor cpio.gz> <observe.sh> <unit.service> <out cpio.gz>
"""
import gzip
import sys

src, observe, unit, out = sys.argv[1:5]
ANCHOR = "    mount -n --move /proc "
INSERT = """    # --- lab block (not part of the firmware): transient observation unit in /run ---
    mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs "${ROOT_MOUNT}/run"
    d="${ROOT_MOUNT}/run/systemd/system"
    mkdir -p "$d/multi-user.target.wants"
    cp /b1507-observe.sh "${ROOT_MOUNT}/run/"
    cp /b1507-observe.service "$d/"
    ln -s ../b1507-observe.service "$d/multi-user.target.wants/b1507-observe.service"
"""


def entries(blob):
    """Yield (name, mode, data) of a newc cpio archive."""
    pos = 0
    while pos + 110 <= len(blob) and blob[pos:pos + 6] in (b"070701", b"070702"):
        f = lambda i: int(blob[pos + 6 + 8 * i:pos + 14 + 8 * i], 16)
        mode, size, ns = f(1), f(6), f(11)
        name = blob[pos + 110:pos + 110 + ns - 1].decode()
        start = (pos + 110 + ns + 3) & ~3
        pos = (start + size + 3) & ~3
        if name == "TRAILER!!!":
            return
        yield name, mode, blob[start:start + size]


def hdr(name, mode, data, ino):
    # c_ino, c_mode, c_uid, c_gid, c_nlink, c_mtime, c_filesize, c_devmajor, c_devminor,
    # c_rdevmajor, c_rdevminor, c_namesize, c_check  (13 x 8 hex digits = 110-byte header)
    fields = [ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0]
    head = b"070701" + b"".join(b"%08X" % x for x in fields)
    assert len(head) == 110
    return (head + name.encode() + b"\0"
            + b"\0" * (-(110 + len(name) + 1) % 4) + data + b"\0" * (-len(data) % 4))


with gzip.open(src) as fh:
    blob = fh.read()
names = dict((n, d) for n, m, d in entries(blob))
init = names["init"].decode()
assert init.count(ANCHOR) == 1, "anchor not found exactly once in vendor /init"
init_lab = init.replace(ANCHOR, INSERT + ANCHOR)
print("vendor /init: %d lines, %d bytes; lab block inserted before line %d"
      % (init.count("\n"), len(init), init[:init.index(ANCHOR)].count("\n") + 1))
extra = b"".join([
    hdr("init-lab", 0o100755, init_lab.encode(), 900001),
    hdr("b1507-observe.sh", 0o100644, open(observe, "rb").read(), 900002),
    hdr("b1507-observe.service", 0o100644, open(unit, "rb").read(), 900003),
    hdr("TRAILER!!!", 0, b"", 900004)]) + b"\0" * 512
with open(out, "wb") as fh:
    fh.write(gzip.compress(blob + extra, 6))
print("wrote %s: vendor archive %d bytes + lab entries %d bytes" % (out, len(blob), len(extra)))
