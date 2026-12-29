#!/usr/bin/env python3
"""What does the vendor fwtool checksum cover? (qemu-mipsel user mode, work files only)"""
import subprocess, sys, zlib, shutil, struct, time, os
fwtool, rootfs, share, u = sys.argv[1:5]
def run(*a):
    r = subprocess.run(["qemu-mipsel", "-L", rootfs, fwtool, *a], capture_output=True, text=True, timeout=120)
    return r.returncode, (r.stdout + r.stderr).strip()
orig = open(share + "/official.bin", "rb").read()
meta = orig[0xA40000:]
def mk(name, blob):
    p = "%s/%s" % (u, name); open(p, "wb").write(blob); return p
def check(name, blob):
    rc, out = run("-i", u + "/m_" + name, mk(name + ".bin", blob))
    print("fwtool -i %-26s rc=%d %s" % (name, rc, out[:60]))
print("== A. flip ONE byte of the image body, keep the vendor metadata block ==")
for name, off in (("flip_kernel@0x1000", 0x1000), ("flip_uimage_hdr@0x20", 0x20), ("flip_squashfs@0x300000", 0x300000), ("flip_squashfs_end@0xa30000", 0xa30000)):
    b = bytearray(orig); b[off] ^= 0x01
    check(name, bytes(b))
print("== B. vendor fwtool -I twice on the same input: is the varying 4-byte field constant? ==")
vals = []
for i in range(2):
    shutil.copy(share + "/no_metadata.bin", u + "/r%d.bin" % i)
    rc, out = run("-I", u + "/meta_official", u + "/r%d.bin" % i)
    n = open(u + "/r%d.bin" % i, "rb").read()
    blk = n[0xA40000:]
    print("run %d rc=%d block_len=%d tail=%s" % (i, rc, len(blk), blk[-20:].hex()))
    vals.append(blk)
    rc2, out2 = run("-i", u + "/m_r%d" % i, u + "/r%d.bin" % i)
    print("     fwtool -i on the re-stamped file: rc=%d %s" % (rc2, out2[:60]))
print("== C. does the checksum depend on the JSON content? restamp with an edited JSON ==")
js = open(u + "/meta_official", "rb").read()
print("extracted meta file len=%d repr tail=%r ; identical to embedded json+\\n: %s" % (len(js), js[-6:], js == meta[16:16 + len(js)]))
for tag, j in (("ver99", js.replace(b"17.01-SNAPSHOT", b"99.99-XXXXXXXX")), ("dev_nc99", js.replace(b'"nc21"', b'"nc99"')), ("extra_key", js.replace(b'"nc21"]', b'"nc21"],"up_model":"X"'))):
    open(u + "/meta_" + tag, "wb").write(j)
    shutil.copy(share + "/no_metadata.bin", u + "/j_%s.bin" % tag)
    rc, out = run("-I", u + "/meta_" + tag, u + "/j_%s.bin" % tag)
    n = open(u + "/j_%s.bin" % tag, "rb").read(); blk = n[0xA40000:]
    print("%-10s rc=%d len=%d tail=%s" % (tag, rc, len(blk), blk[-20:].hex()))
    rc2, out2 = run("-i", u + "/m_" + tag, u + "/j_%s.bin" % tag)
    print("           fwtool -i: rc=%d %s ; extracted=%r" % (rc2, out2[:60], open(u + "/m_" + tag, "rb").read()[:70]))
print("== D. is the 4-byte field a CRC32 of the json? brute-force a few ranges/functions on the vendor block ==")
targets = {meta[-12:-8].hex(): "vendor", vals[0][-12:-8].hex(): "restamped"}
print("target fields:", targets, " vendor block head:", meta[:20].hex(), " restamped head:", vals[0][:20].hex())
def crcs(buf):
    out = {}
    out["crc32"] = zlib.crc32(buf) & 0xFFFFFFFF
    s = sum(buf) & 0xFFFFFFFF; out["sum32"] = s
    out["adler"] = zlib.adler32(buf) & 0xFFFFFFFF
    return out
found = False
blocks = {"vendor": meta, "restamped": vals[0]}
for bname, blk in blocks.items():
    js0 = blk.find(b"{"); je = blk.rfind(b"}") + 1
    ranges = {"json": blk[js0:je], "json+nl": blk[js0:je + 1], "hdr0+json": blk[:je], "hdr0+json+FWx0": blk[:je + 1 + 4], "json..FWx0": blk[js0:je + 1 + 4],
              "pre16+json": blk[:je] if bname == "vendor" else blk[:je], "all_before_field": blk[:blk.find(b"FW") + 4], "block_minus_tail8": blk[:-8], "block_minus_len": blk[:-1]}
    for rn, buf in ranges.items():
        for fn, v in crcs(buf).items():
            for enc, hx in (("be", struct.pack(">I", v).hex()), ("le", struct.pack("<I", v).hex())):
                if hx == targets[bname]:
                    print("MATCH %s: %s(%s) %s" % (bname, fn, rn, enc)); found = True
print("brute-force match found:", found)
