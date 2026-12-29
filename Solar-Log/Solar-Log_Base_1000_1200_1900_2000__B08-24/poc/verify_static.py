#!/usr/bin/env python3
"""B08-24 independent static re-verification (read-only on the firmware; scratch output only).

Own container parser (gzip member -> [u8 n][name, NUL padded][u32 LE size][payload XOR 0xd3] records
-> trailing signature block) and direct UBIFS reads through the ubireader API, i.e. nothing is taken
from an earlier extraction tree.

Usage:  ~/.conda/envs/iotverify/bin/python -I verify_static.py <firmware.bin> <scratch out dir>
"""
import hashlib
import stat
import struct
import sys
import zlib
from pathlib import Path

from ubireader.ubi_io import ubi_file
from ubireader.ubifs import ubifs, walk
from ubireader.ubifs.output import process_reg_file
from ubireader.utils import guess_leb_size

PASSWORD = b"irX[T[g:wQkkH4Hia7Q_F"


def container(fw, out):
    raw = fw.read_bytes()
    print("[container] file %s bytes %d sha256 %s" % (fw.name, len(raw), hashlib.sha256(raw).hexdigest()))
    print("[container] magic %s  gzip mtime field %d" % (raw[:3].hex(), struct.unpack_from("<I", raw, 4)[0]))
    d = zlib.decompressobj(31)
    a = d.decompress(raw)
    assert d.eof, "gzip member not terminated"
    print("[container] gzip member uncompressed %d bytes, trailing %d bytes" % (len(a), len(d.unused_data)))
    recs, pos = {}, 0
    while pos < len(a):
        n = a[pos]
        name_raw = a[pos + 1:pos + 1 + n]
        name = name_raw.rstrip(b"\0").decode("ascii")
        assert name_raw == name.encode() + b"\0" * (n - len(name)), "NUL padding"
        pos += n + 1
        size = struct.unpack_from("<I", a, pos)[0]
        pos += 4
        dec = bytes(b ^ 0xD3 for b in a[pos:pos + size])
        recs[name] = dec
        print("[record] %-22s payload@%-9d size %-9d name_len %d decoded_head %s sha256 %s"
              % (name, pos, size, n, dec[:4].hex(), hashlib.sha256(dec).hexdigest()))
        if size <= 64:
            print("          decoded: %r" % dec)
        pos += size
    print("[container] records end at %d of %d" % (pos, len(a)))
    tr = d.unused_data
    (out / "trailing.bin").write_bytes(tr)
    pem_b = tr.find(b"-----BEGIN PUBLIC KEY-----")
    pem_e = tr.find(b"-----END PUBLIC KEY-----")
    print("[trailing] %d bytes; header before PEM %d bytes; PEM key at %d..%d (%d bytes); after PEM %d bytes"
          % (len(tr), pem_b, pem_b, pem_e, pem_e + len(b"-----END PUBLIC KEY-----") - pem_b,
             len(tr) - (pem_e + len(b"-----END PUBLIC KEY-----"))))
    print("[trailing] header hex  :", tr[:pem_b].hex())
    print("[trailing] header ascii: %r" % tr[:pem_b])
    tail = tr[pem_e + len(b"-----END PUBLIC KEY-----"):]
    print("[trailing] tail %d bytes, first 32: %s" % (len(tail), tail[:32].hex()))
    (out / "vendor_pub.pem").write_bytes(tr[pem_b:pem_e + len(b"-----END PUBLIC KEY-----")] + b"\n")
    (out / "tail.bin").write_bytes(tail)
    return recs


def load(path):
    src = ubi_file(str(path), guess_leb_size(str(path)), 0, path.stat().st_size)
    fs = ubifs(src)
    nodes, errors = {}, []
    walk.index(fs, fs.master_node.root_lnum, fs.master_node.root_offs, nodes, errors)
    assert not errors, errors
    return fs, nodes


def files(fs, nodes):
    """yield (path, inode_dict) for every entry"""
    def visit(inum, rel):
        yield rel, nodes[inum]
        for ent in nodes[inum].get("dent", []):
            yield from visit(ent.inum, (ent.name if rel == "" else rel + "/" + ent.name))
    yield from visit(1, "")


def show(text, first, last, label):
    lines = text.splitlines()
    print("---- %s (lines %d-%d of %d) ----" % (label, first, last, len(lines)))
    for i in range(first, min(last, len(lines)) + 1):
        print("%3d  %s" % (i, lines[i - 1]))


def main():
    fw, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    recs = container(fw, out)
    for name, data in recs.items():
        (out / name.split("/")[-1]).write_bytes(data)

    for img in ("b:/temp/root.ubifs", "b:/temp/slcore.ubifs"):
        fs, nodes = load(out / img.split("/")[-1])
        hits, n_reg, n_all = [], 0, 0
        index = {}
        for rel, node in files(fs, nodes):
            n_all += 1
            ino = node["ino"]
            kind = stat.S_IFMT(ino.mode)
            index[rel] = (ino, kind, [e.name for e in node.get("dent", [])] if "dent" in node else None)
            if kind == stat.S_IFREG and ino.size:
                n_reg += 1
                data = process_reg_file(fs, node, rel, nodes)
                assert len(data) == ino.size, (rel, len(data), ino.size)
                off = data.find(PASSWORD)
                if off >= 0:
                    hits.append((rel, off, ino.size, hashlib.sha256(data).hexdigest()))
        print("[search] %s: %d index entries, %d non-empty regular files searched for the password literal; hits: %s"
              % (img, n_all, n_reg, hits))
        if not img.startswith("b:/temp/root"):
            continue
        # direct lookups by path
        def node_of(rel):
            inum = 1
            for part in rel.split("/"):
                inum = next(e.inum for e in nodes[inum]["dent"] if e.name == part)
            return nodes[inum]
        def content(rel):
            return process_reg_file(fs, node_of(rel), rel, nodes)
        def mode(rel):
            return stat.filemode(node_of(rel)["ino"].mode)
        def uidgid(rel):
            i = node_of(rel)["ino"]
            return "%d:%d" % (i.uid, i.gid)

        for rel in ("etc/init.d/checkrootlogin.sh", "etc/init.d/check-integrity.sh", "etc/ssh/sshd_config",
                    "etc/shadow", "etc/shadow.new", "etc/passwd", "etc/inittab", "etc/init.d/iptables_init",
                    "etc/pam.d/sshd", "etc/init.d/sshd", "etc/securetty", "etc/os-release", "etc/buildinfo"):
            try:
                c = content(rel)
            except StopIteration:
                print("---- %s: NOT PRESENT" % rel)
                continue
            print("---- %s: %s %s %d bytes sha256 %s" % (rel, mode(rel), uidgid(rel), len(c), hashlib.sha256(c).hexdigest()))
            (out / ("file_" + rel.replace("/", "__"))).write_bytes(c)
        show(content("etc/init.d/checkrootlogin.sh").decode("latin1"), 1, 30, "etc/init.d/checkrootlogin.sh")
        show(content("etc/init.d/check-integrity.sh").decode("latin1"), 1, 95, "etc/init.d/check-integrity.sh")
        print("---- etc/shadow (first 3 lines) ----")
        for l in content("etc/shadow").decode("latin1").splitlines()[:3]:
            print("   ", l)
        print("---- etc/shadow.new (first 3 lines, %d lines) ----" % len(content("etc/shadow.new").splitlines()))
        for l in content("etc/shadow.new").decode("latin1").splitlines()[:3]:
            print("   ", l)
        print("---- etc/shadow line count %d, etc/shadow.new line count %d"
              % (len(content("etc/shadow").splitlines()), len(content("etc/shadow.new").splitlines())))
        print("---- etc/passwd root line ----")
        print("   ", [l for l in content("etc/passwd").decode("latin1").splitlines() if l.startswith("root:")])
        print("---- etc/ssh/sshd_config: non-comment lines mentioning auth / root / port ----")
        for i, l in enumerate(content("etc/ssh/sshd_config").decode("latin1").splitlines(), 1):
            s = l.strip()
            if s and not s.startswith("#") and any(k in s for k in ("PermitRootLogin", "PasswordAuthentication", "KbdInteractive", "UsePAM", "Port", "PubkeyAuthentication", "PermitEmptyPasswords", "AllowUsers", "DenyUsers", "DenyGroups", "AllowGroups", "Match", "AuthorizedKeysFile", "StrictModes", "HostKey", "ListenAddress")):
                print("%4d  %s" % (i, l))
        print("---- etc/ssh/sshd_config: active (non-comment, non-blank) line count %d"
              % sum(1 for l in content("etc/ssh/sshd_config").decode("latin1").splitlines() if l.strip() and not l.strip().startswith("#")))
        print("---- etc/ssh/ directory listing ----")
        for e in index["etc/ssh"][2]:
            ino, kind, _ = index["etc/ssh/" + e]
            print("    %-28s %s" % (e, stat.filemode(ino.mode)))
        print("---- etc/init.d/ssh_config? / drop-in dirs ----")
        for rel in ("etc/ssh/sshd_config.d", "etc/ssh/ssh_config.d", "etc/default/sshd", "etc/sysconfig/sshd", "etc/pam.d/sshd", "etc/security/access.conf", "etc/security/pam_pwfail.conf"):
            if rel in index:
                kind = index[rel][1]
                print("    %s: %s" % (rel, "dir " + str(index[rel][2]) if kind == stat.S_IFDIR else "file %r" % content(rel)[:600]))
            else:
                print("    %s: not present" % rel)
        print("---- etc/rc5.d ----")
        for e in sorted(index["etc/rc5.d"][2]):
            node = node_of("etc/rc5.d/" + e)
            tgt = node["ino"].data.decode() if stat.S_ISLNK(node["ino"].mode) else "?"
            print("    %-28s -> %s" % (e, tgt))
        print("---- other rc dirs mentioning the three scripts ----")
        for d in sorted(r for r in index if r.startswith("etc/rc") and index[r][1] == stat.S_IFDIR):
            for e in sorted(index[d][2]):
                if any(k in e for k in ("checkrootlogin", "sshd", "check-integrity")):
                    print("    %s/%s" % (d, e))
        print("---- etc/inittab ----")
        for l in content("etc/inittab").decode("latin1").splitlines():
            print("    ", l)
        it = content("etc/init.d/iptables_init").decode("latin1").splitlines()
        print("---- etc/init.d/iptables_init: %d lines; lines with sshd/22/%s ----"
              % (len(it), [i for i, l in enumerate(it, 1) if "sshd" in l or "22" in l]))
        print("---- password literal hits inside etc/init.d/iptables_init: %r" % (PASSWORD in content("etc/init.d/iptables_init"),))
        for rel in ("etc/os-release", "etc/buildinfo"):
            print("---- %s ----" % rel)
            for l in content(rel).decode("latin1").splitlines()[:12]:
                print("    ", l)
        print("---- /etc/shadow mtime %d, /etc/shadow.new mtime %d" % (node_of("etc/shadow")["ino"].mtime_sec, node_of("etc/shadow.new")["ino"].mtime_sec))


if __name__ == "__main__":
    main()
