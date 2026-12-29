#!/usr/bin/env python
"""Build a lab initramfs (newc cpio) from the two UBIFS images inside the B08-24 package.

Needs the conda env (ubireader module):  ~/.conda/envs/iotverify/bin/python build_initramfs.py ...

File modes / owners / mtimes are taken from the UBIFS index, so the vendor init scripts are
executable and sshd's StrictModes checks see the factory permissions. Every vendor file is copied
byte for byte from the ubireader extraction; the only lab additions are:
  /dev/console, /dev/null, /lab/start (rdinit) and /lab/watch (read-only state snapshots on the
  console). Optional switches change exactly one thing each:
  --drop-shadow   omit /etc/shadow          (trigger simulation: shadow file lost)
  --hostkeys DIR  add pre-generated sshd host keys (rsa / ecdsa / ed25519) so that the vendor
                  boot does not have to run ssh-keygen under TCG (not part of the vulnerability)
  --no-shadow-new omit /etc/shadow.new      (control: no merge at boot)
  --label TEXT    printed by /lab/start on the console
"""
import argparse
import hashlib
import json
import os
import stat
from pathlib import Path

from ubireader.ubi_io import ubi_file
from ubireader.ubifs import ubifs, walk
from ubireader.utils import guess_leb_size

START = r"""#!/bin/sh
# B08-24 lab init: mount the pseudo file systems, start the observer, hand over to the vendor init.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /opt/sldata/bundles
echo "B08-24 LAB boot: __LABEL__"
uname -a
/lab/watch </dev/null >/dev/console 2>&1 &
echo "B08-24 LAB: exec firmware /sbin/init (unmodified)"
exec /sbin/init
"""

WATCH = r"""#!/bin/sh
# B08-24 lab observer: read-only snapshots of the state that matters for checkrootlogin.sh / sshd.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
snap() {
  echo "=== B08-24 snapshot $1 (uptime $(cut -d' ' -f1 /proc/uptime)) ==="
  echo "[shadow] $(grep '^root:' /etc/shadow 2>&1)"
  echo "[shadow.new present] $( [ -e /etc/shadow.new ] && echo yes || echo no )"
  echo "[sshd_config] $(grep -n '^PermitRootLogin' /etc/ssh/sshd_config)"
  echo "[sshd_config] $(grep -n '^UsePAM' /etc/ssh/sshd_config)"
  echo "[sshd procs] $(ps w | grep '[s]shd' | tr -s ' ' | tr '\n' ';')"
  echo "[listeners] $(netstat -lnt 2>/dev/null | grep ':22 ' | tr -s ' ')"
  echo "[addr] $(ip -4 -br addr 2>/dev/null | tr -s ' ' | tr '\n' ';')"
  echo "[init.d rc5] $(ls /etc/rc5.d/ | grep -E 'sshd|checkrootlogin|check-integrity' | tr '\n' ' ')"
  echo "=== B08-24 snapshot $1 done ==="
}
for t in 20 25 45 90; do
  sleep $t
  snap $t
done
sleep 60
echo "=== B08-24 observe done ==="
"""


class Cpio:
    def __init__(self, path):
        self.f = open(path, "wb")
        self.ino = 0

    def _pad(self):
        self.f.write(b"\0" * (-self.f.tell() % 4))

    def put(self, name, mode, data=b"", uid=0, gid=0, nlink=1, mtime=0, major=0, minor=0):
        self.ino += 1
        bname = name.encode() + b"\0"
        hdr = (self.ino, mode, uid, gid, nlink, mtime, len(data), 0, 0, major, minor, len(bname), 0)
        self.f.write(b"070701" + "".join("%08x" % (v & 0xFFFFFFFF) for v in hdr).encode() + bname)
        self._pad()
        self.f.write(data)
        self._pad()

    def close(self):
        self.put("TRAILER!!!", 0)
        self.f.write(b"\0" * (-self.f.tell() % 512))
        self.f.close()


def load_image(ubifs_path, tree, prefix, cpio, skip, stats):
    src = ubi_file(str(ubifs_path), guess_leb_size(str(ubifs_path)), 0, os.stat(ubifs_path).st_size)
    fs = ubifs(src)
    nodes, errors = {}, []
    walk.index(fs, fs.master_node.root_lnum, fs.master_node.root_offs, nodes, errors)
    assert not errors, errors

    def visit(inum, rel):
        ino = nodes[inum]["ino"]
        p = tree / rel if str(rel) != "." else tree
        top = str(rel) == "."
        if top and not prefix:
            name = None                      # "/" already exists in the initramfs
        else:
            name = (prefix + "/" if prefix else "") + str(rel)
        if name is None:
            pass
        elif name in skip:
            stats["skipped"].append(name)
        else:
            if stat.S_ISLNK(ino.mode):
                cpio.put(name, ino.mode, os.readlink(p).encode(), ino.uid, ino.gid, 1, ino.mtime_sec)
            elif stat.S_ISREG(ino.mode):
                cpio.put(name, ino.mode, p.read_bytes(), ino.uid, ino.gid, 1, ino.mtime_sec)
            elif stat.S_ISDIR(ino.mode):
                cpio.put(name, ino.mode, b"", ino.uid, ino.gid, 2, ino.mtime_sec)
            else:
                stats["skipped_special"].append((name, oct(ino.mode)))
                return
            stats["entries"] += 1
        for ent in nodes[inum].get("dent", []):
            assert ent.name not in (".", "..") and "/" not in ent.name, ent.name
            visit(ent.inum, Path(ent.name) if str(rel) == "." else rel / ent.name)

    visit(1, Path("."))
    stats["inodes"] = len(nodes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root-ubifs", required=True)
    ap.add_argument("--root-tree", required=True)
    ap.add_argument("--slcore-ubifs", required=True)
    ap.add_argument("--slcore-tree", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="pristine")
    ap.add_argument("--drop-shadow", action="store_true")
    ap.add_argument("--no-shadow-new", action="store_true")
    ap.add_argument("--hostkeys", help="directory with ssh_host_{rsa,ecdsa,ed25519}_key{,.pub}")
    a = ap.parse_args()

    skip = set()
    if a.drop_shadow:
        skip.add("etc/shadow")
    if a.no_shadow_new:
        skip.add("etc/shadow.new")

    stats = {"entries": 0, "skipped": [], "skipped_special": []}
    cpio = Cpio(a.out)
    load_image(a.root_ubifs, Path(a.root_tree), "", cpio, skip, stats)
    load_image(a.slcore_ubifs, Path(a.slcore_tree), "opt/slcore", cpio, skip, stats)
    cpio.put("dev/console", 0o020600, major=5, minor=1)
    cpio.put("dev/null", 0o020666, major=1, minor=3)
    cpio.put("lab", 0o040755)
    cpio.put("lab/start", 0o100755, START.replace("__LABEL__", a.label).encode())
    cpio.put("lab/watch", 0o100755, WATCH.encode())
    if a.hostkeys:
        for k in sorted(Path(a.hostkeys).iterdir()):
            if k.name.startswith("ssh_host_") and k.name.endswith(("_key", "_key.pub")):
                cpio.put("etc/ssh/" + k.name, 0o100600 if k.name.endswith(".key") else 0o100644,
                         k.read_bytes())
    cpio.close()
    stats["size"] = os.path.getsize(a.out)
    stats["sha256"] = hashlib.sha256(open(a.out, "rb").read()).hexdigest()
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
