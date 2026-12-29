#!/usr/bin/env python3
"""Minimal U-Boot FIT (Flattened Image Tree / FDT) reader/writer, Python stdlib only.

Used to verify, against the *real* firmware file, that
  * every /images/* node in the ePMP AX image carries only a `crc32` value sub-node
    (no signature node anywhere),
  * the `script` sub-image (flash.scr) is not listed in the signed manifest digest table,
  * all other payload digests match the manifest and the four DSA signatures verify
    (i.e. the signed chain is real, but does not cover the boot script).

Usage:
  fit_tool.py info    <image.img> [--out list.tsv]
  fit_tool.py extract <image.img> <outdir>
  fit_tool.py verify  <image.img> <outdir> <dsa_pub.pem> [--openssl <path>]
                     (CRC32 of every image, SHA-256 vs manifest table, DSA signatures)
"""
import hashlib
import os
import struct
import subprocess
import sys
import zlib

FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9
FDT_MAGIC = 0xD00DFEED


def _pad4(b):
    return b + b"\0" * (-len(b) % 4)


class FIT:
    def __init__(self, src):
        self.data = src if isinstance(src, (bytes, bytearray)) else open(src, "rb").read()
        d = self.data
        (magic, self.totalsize, off_struct, off_strings, _rsv, self.version,
         _last, _cpu, size_strings, _size_struct) = struct.unpack(">10I", d[:40])
        if magic != FDT_MAGIC:
            raise SystemExit("not a FIT image (bad magic 0x%08x)" % magic)
        strings = d[off_strings:off_strings + size_strings]
        pos = off_struct
        cur, nodes, order, noff = [], {}, [], {}
        while True:
            tok, = struct.unpack(">I", d[pos:pos + 4])
            pos += 4
            if tok == FDT_BEGIN_NODE:
                noff_tok = pos - 4
                end = d.index(b"\0", pos)
                cur.append(d[pos:end].decode("latin1"))
                pos = (end + 4) & ~3
                path = "/" + "/".join(x for x in cur if x)
                nodes[path], _last = {}, path
                order.append(path)
                noff[path] = noff_tok - off_struct  # libfdt node offset (relative to the struct block)
            elif tok == FDT_END_NODE:
                cur.pop()
            elif tok == FDT_PROP:
                length, nameoff = struct.unpack(">II", d[pos:pos + 8])
                pos += 8
                val = bytes(d[pos:pos + length])
                pos = (pos + length + 3) & ~3
                name = strings[nameoff:strings.index(b"\0", nameoff)].decode("latin1")
                nodes[_last][name] = val
            elif tok == FDT_NOP:
                continue
            elif tok == FDT_END:
                break
            else:
                raise SystemExit("bad FDT token %d at 0x%x" % (tok, pos - 4))
        self.nodes, self.order, self.noff = nodes, order, noff

    # -- helpers ---------------------------------------------------------
    def images(self):
        for n in self.order:
            if n.startswith("/images/") and n.count("/") == 2:
                yield n

    def children(self, path):
        return [n for n in self.order if n.startswith(path + "/") and n.count("/") == path.count("/") + 1]

    def prop(self, node, name, default=""):
        value = self.nodes[node].get(name)
        return value.decode("latin1").rstrip("\0") if value is not None else default

    def data_offset(self, node):
        data = self.nodes[node].get("data", b"")
        return self.data.find(data) if data else -1

    def images_info(self):
        """(name, description, type, arch, os, compression, size, file_offset, [(algo, value_hex)])"""
        for n in self.images():
            hashes = []
            for h in self.children(n):
                hashes.append((self.prop(h, "algo"), self.nodes[h].get("value", b"").hex()))
            yield (n[len("/images/"):], self.prop(n, "description"), self.prop(n, "type"),
                   self.prop(n, "arch"), self.prop(n, "os"), self.prop(n, "compression"),
                   len(self.nodes[n].get("data", b"")), self.data_offset(n), hashes)

    def image_data(self, name):
        return self.nodes["/images/" + name].get("data", b"")


def build_fdt(nodes):
    """Serialise {path: {prop: bytes}} (paths in insertion order) back into an FDT blob."""
    stroff, strings, body = {}, b"", b""

    def prop(name, val):
        nonlocal strings
        if name not in stroff:
            stroff[name] = len(strings)
            strings += name.encode() + b"\0"
        return struct.pack(">III", FDT_PROP, len(val), stroff[name]) + _pad4(val)

    def emit(path):
        nonlocal body
        body += struct.pack(">I", FDT_BEGIN_NODE) + _pad4(path.rsplit("/", 1)[-1].encode() + b"\0")
        for k, v in nodes[path].items():
            body += prop(k, v)
        depth = path.count("/") if path != "/" else 0
        for c in nodes:
            if c != "/" and c.count("/") == depth + 1 and c.rsplit("/", 1)[0] == path \
                    or (depth == 0 and c != "/" and c.count("/") == 1):
                emit(c)
        body += struct.pack(">I", FDT_END_NODE)

    emit("/")
    body += struct.pack(">I", FDT_END)
    off_rsv, off_struct = 40, 56                    # header, then one terminating rsvmap entry
    off_strings = off_struct + len(body)
    totalsize = off_strings + len(strings)
    totalsize += -totalsize % 4
    header = struct.pack(">10I", FDT_MAGIC, totalsize, off_struct, off_strings, off_rsv, 17, 16, 0,
                         len(strings), len(body))
    return header + b"\0" * 16 + body + strings + b"\0" * (totalsize - off_strings - len(strings))


def cmd_info(path, out=None):
    fit = FIT(path)
    algos, rows = set(), []
    for name, desc, typ, arch, os_, comp, size, off, hashes in fit.images_info():
        algos.update(a for a, _ in hashes)
        rows.append((name, desc, typ, arch, os_, comp, size, "0x%x" % off, hashes))
    print("file            : %s (%d bytes)" % (path, len(fit.data)))
    print("FIT version     : %d, totalsize %d, /images nodes: %d" % (fit.version, fit.totalsize, len(rows)))
    print("hash algorithms : %s" % sorted(algos))
    print("signature nodes : %d" % sum(1 for n in fit.order
                                        if any(k in n.split("/")[-1].lower() for k in ("sign", "rsa", "dsa"))))
    print()
    print("%-40s %-10s %-8s %-6s %-8s %-11s %-10s %s" %
          ("node", "type", "arch", "os", "compress", "size", "file@off", "description"))
    for name, desc, typ, arch, os_, comp, size, off, hashes in fit.images_info():
        print("%-40s %-10s %-8s %-6s %-8s %-11s 0x%-8x %s" % (name, typ, arch, os_, comp, size, off, desc))
    if out:
        with open(out, "w") as fh:
            for r in rows:
                fh.write("\t".join(str(x) for x in r) + "\n")
        print("\nwritten: %s" % out)


def cmd_extract(path, outdir):
    fit = FIT(path)
    os.makedirs(outdir, exist_ok=True)
    for name, *_ in fit.images_info():
        with open(os.path.join(outdir, name), "wb") as fh:
            fh.write(fit.image_data(name))
    for n in ("/configurations", "/configurations/default"):
        if n in fit.nodes:
            print(n, {k: v.decode("latin1") for k, v in fit.nodes[n].items()})
    print("extracted %d images to %s" % (len(list(fit.images())), outdir))


def parse_manifest(text):
    """manifest.mf: '<Key>=<Value>' header lines, then ';<file>=<sha256>' lines."""
    files, meta = [], {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(";"):
            name, _, digest = line[1:].partition("=")
            files.append((name.strip(), digest.strip()))
        else:
            k, _, v = line.partition("=")
            meta[k.strip()] = v.strip()
    return meta, files


def cmd_verify(path, outdir, pubkey, openssl="openssl"):
    fit = FIT(path)
    os.makedirs(outdir, exist_ok=True)
    keep = ("manifest", "manifest_dgst", "preupdate", "preupdate_dgst",
            "postupdate", "postupdate_dgst", "firmware_dgst", "version", "script")
    ubi = [n for n in fit.images() if n.startswith("/images/ubi-")]
    keep = keep + tuple(u[8:] for u in ubi)
    for name in keep:
        with open(os.path.join(outdir, name), "wb") as fh:
            fh.write(fit.image_data(name))
    meta, files = parse_manifest(fit.image_data("manifest").decode("latin1"))
    for k, v in meta.items():
        print("manifest %-17s: %s" % (k, (v[:74] + "...(%d values)" % len(v.split(";"))) if len(v) > 80 else v))
    table = {fname: digest for fname, digest in files}
    print("manifest digest table: %d lines ';<file>=<sha256>' (%d distinct names)" % (len(files), len(table)))
    crc_bad = crc_n = payload = sha_ok = 0
    uncovered = []
    for name, desc, typ, arch, os_, comp, size, off, hashes in fit.images_info():
        data = fit.image_data(name)
        for algo, value in hashes:
            crc_n += 1
            if algo != "crc32" or struct.pack(">I", zlib.crc32(data) & 0xFFFFFFFF) != bytes.fromhex(value):
                crc_bad += 1
        if desc in table:
            payload += 1
            sha_ok += hashlib.sha256(data).hexdigest() == table[desc]
        elif desc not in ("manifest.mf", "manifest_sign.dgst", "fw_sign.dgst", "preupdate.sh",
                          "preupdate.dgst", "postupdate.sh", "postupdate.dgst"):
            uncovered.append("%s (%s, %d bytes)" % (name, desc, size))
    print("FIT hash nodes  : %d checked, algorithm crc32 only, %d mismatch" % (crc_n, crc_bad))
    print("manifest digests: %d/%d payload nodes match the sha256 listed in the manifest" % (sha_ok, payload))
    print("FIT nodes NOT covered by any signature: %s" % (uncovered or "none"))
    for sig, target in (("manifest_dgst", "manifest"), ("preupdate_dgst", "preupdate"),
                        ("postupdate_dgst", "postupdate"), ("firmware_dgst", ubi[0][8:])):
        r = subprocess.run([openssl, "dgst", "-sha256", "-verify", pubkey,
                            "-signature", os.path.join(outdir, sig), os.path.join(outdir, target)],
                           capture_output=True, text=True)
        print("openssl dgst -sha256 -verify dsa_pub.pem  %-16s over %-44s => %s" %
              (sig, target, (r.stdout + r.stderr).strip()))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    if sys.argv[1] == "info":
        cmd_info(sys.argv[2], sys.argv[4] if len(sys.argv) > 4 and sys.argv[3] == "--out" else None)
    elif sys.argv[1] == "extract":
        cmd_extract(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "verify":
        cmd_verify(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        raise SystemExit(__doc__)
