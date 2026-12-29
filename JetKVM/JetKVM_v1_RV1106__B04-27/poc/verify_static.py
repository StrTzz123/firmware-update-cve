#!/usr/bin/env python3
"""Static re-verification of the B04-27 (JetKVM v1, update_ota.tar v0.2.8) update-chain findings.

Python stdlib only. Read-only on the firmware. Prints, for the real archive:
  1. tar members + SHA-256 (is there any manifest / signature / checksum file?)
  2. the FIT (flattened device tree) of uboot.img and boot.img: /configurations properties,
     every `signature` / `hash` node and its properties (is there a signature `value`?)
  3. the U-Boot control DTB carried in uboot.img: number of `/signature` public-key nodes
  4. the kernel carried in boot.img: version string, `dm-verity` / IMA / verity occurrences

usage: python -I verify_static.py <update_ota.tar>   (> output.txt)
"""
import hashlib
import lzma
import re
import struct
import sys
import tarfile


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def parse_fdt(blob):
    """-> {node path: {prop: bytes}}; standard FDT v17 structure block."""
    magic, totalsize, off_struct, off_strings = struct.unpack_from(">4I", blob, 0)
    if magic != 0xD00DFEED:
        raise ValueError("not an FDT")
    pos, stack, nodes = off_struct, [], {}
    while True:
        tok = struct.unpack_from(">I", blob, pos)[0]
        pos += 4
        if tok == 1:  # FDT_BEGIN_NODE
            end = blob.index(b"\0", pos)
            name = blob[pos:end].decode("latin1")
            pos = (end + 1 + 3) & ~3
            stack.append(name)
            path = "/" + "/".join(p for p in stack if p)
            nodes.setdefault(path, {})
        elif tok == 2:  # FDT_END_NODE
            stack.pop()
        elif tok == 3:  # FDT_PROP
            length, nameoff = struct.unpack_from(">II", blob, pos)
            pos += 8
            val = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
            nend = off_strings + nameoff
            pname = blob[nend:blob.index(b"\0", nend)].decode("latin1")
            nodes["/" + "/".join(p for p in stack if p)][pname] = val
        elif tok == 9:
            break
    return nodes, totalsize


def show_val(v):
    if v.endswith(b"\0") and any(32 <= c < 127 for c in v) and all(c == 0 or 32 <= c < 127 for c in v[:-1]):
        parts = v[:-1].split(b"\0")
        return " ".join('"%s"' % p.decode() for p in parts)
    if len(v) == 4:
        return "%08x" % struct.unpack(">I", v)[0]
    return "<%d bytes> %s" % (len(v), v[:16].hex())


def fit_report(name, data):
    nodes, totalsize = parse_fdt(data)
    print(f"\n== {name}: FIT (flattened device tree image)")
    print(f"  fdt totalsize=0x{totalsize:x}  sha256={sha256(data)}")
    for path, props in nodes.items():
        if path.startswith("/configurations"):
            print(f"  {path}")
            for k, v in props.items():
                print(f"      {k} = {show_val(v)}")
    print("  -- integrity-related nodes (signature / hash / digest) with ALL their properties:")
    found = False
    for path, props in nodes.items():
        if re.search(r"/(signature|hash|digest)$", path):
            found = True
            print(f"  {path}")
            for k, v in props.items():
                print(f"      {k} = {show_val(v)}")
            if path.endswith("/signature"):
                for want in ("value", "hashed-nodes"):
                    print(f"      -> has '{want}': {want in props}")
    if not found:
        print("  (none)")
    return nodes


def external_data(img, nodes, path):
    p = nodes[path]
    if "data-position" in p:
        off = struct.unpack(">I", p["data-position"])[0]
    else:  # data-offset is relative to the aligned end of the FDT header block
        off = (struct.unpack(">I", img[:4][4:8])[0] + 3) & ~3
        off += struct.unpack(">I", p["data-offset"])[0]
    size = struct.unpack(">I", p["data-size"])[0] if "data-size" in p else len(p["data"])
    return off, img[off:off + size]


def main():
    tar_path = sys.argv[1]
    def p(*a):
        print(*a)
    members = {}
    with tarfile.open(tar_path) as tf:
        p("== update_ota.tar members")
        for m in tf.getmembers():
            d = tf.extractfile(m).read()
            members[m.name] = d
            p(f"  {m.name:<12} {m.size:>9} B  sha256={sha256(d)}")
        p(f"  files matching manifest/signature/checksum patterns: "
          f"{[n for n in members if re.search(r'(?i)(manifest|sig|sha|md5|crc|cert|pem|key)', n)]}")
    boot, uboot = members["boot.img"], members["uboot.img"]

    n_ub = fit_report("uboot.img", uboot)
    n_boot = fit_report("boot.img", boot)

    p("\n== U-Boot control DTB (uboot.img /images/fdt, the device tree U-Boot runs with)")
    off, dtb = external_data(uboot, n_ub, "/images/fdt")
    dn, _ = parse_fdt(dtb)
    sig_nodes = [k for k in dn if re.search(r"(^|/)signature", k)]
    key_props = [(k, n) for k, pr in dn.items() for n in pr if n.startswith("key-")]
    p(f"  bytes 0x{off:x}..0x{off + len(dtb):x}, {len(dn)} nodes")
    p(f"  nodes named 'signature*': {len(sig_nodes)}")
    p(f"  properties named 'key-*' (rk,key-name-hint / key-source): {len(key_props)}")
    p(f"  any property containing 'modulus' or 'rsa': "
      f"{sum(1 for pr in dn.values() for n in pr if re.search('(?i)modulus|rsa', n))}")

    p("\n== kernel (boot.img /images/kernel, xz-compressed zImage)")
    off, kimg = external_data(boot, n_boot, "/images/kernel")
    z = kimg.rindex(b"\xfd7zXZ\x00")
    im = lzma.LZMADecompressor().decompress(kimg[z:], max_length=64 * 1024 * 1024)
    ver = re.search(rb"Linux version [^\x00\n]{5,200}", im)
    p(f"  xz payload at 0x{off:x}+0x{z:x}, decompressed {len(im)} B")
    p(f"  {ver.group(0).decode() if ver else 'version string not found'}")
    for needle in (b"dm-verity", b"verity", b"integrity", b"CONFIG_IMA", b"evm"):
        p(f"  occurrences of {needle!r}: {im.count(needle)}")
    ba, _ = parse_fdt(external_data(boot, n_boot, "/images/fdt")[1])
    p("  //chosen/bootargs of the board DTB: %s" % ba["/chosen"].get("bootargs", b"?").decode(errors="replace").strip("\0"))



if __name__ == "__main__":
    main()
