#!/usr/bin/env python3
"""Probe the vendor fwtool (qemu-mipsel user mode) to understand the metadata block check. Read-only on the vendor image."""
import hashlib, struct, subprocess, sys, zlib, os, binascii
fwtool, rootfs, share, u = sys.argv[1:5]
def run(*a):
    r = subprocess.run(["qemu-mipsel", "-L", rootfs, fwtool, *a], capture_output=True, text=True, timeout=120)
    return r.returncode, (r.stdout + r.stderr).strip()
orig = open(share + "/official.bin", "rb").read()
meta = orig[0xA40000:]
print("metadata block (168 bytes) hex:")
for i in range(0, len(meta), 32):
    print("  %04x: %s" % (i, meta[i:i+32].hex()))
js = meta.find(b"{"); je = meta.rfind(b"}") + 1
print("json: offset %d..%d in block (%d bytes), trailing after json: %r" % (js, je, je - js, meta[je:]))
cands = {
 "crc32(json)": zlib.crc32(meta[js:je]), "crc32(json+\\n)": zlib.crc32(meta[js:je+1]),
 "crc32(16B hdr..json end)": zlib.crc32(meta[:je]), "crc32(block[0:je] without magic?)": zlib.crc32(meta[4:je]),
 "crc32(json..before len) block[js:166]": zlib.crc32(meta[js:166]), "crc32(hdr+json+FW..)=block[:166]": zlib.crc32(meta[:166]),
 "adler32(json)": zlib.adler32(meta[js:je]),
 "crc32(whole image before block)": zlib.crc32(orig[:0xA40000]), "crc32(kernel+squashfs)": zlib.crc32(orig[:10691349]),
 "crc32(json padded to 164?)": zlib.crc32(meta[16:16+148]),
}
for k, v in cands.items():
    print("  %-38s be=%08x le=%s" % (k, v, struct.pack("<I", v).hex()))
print("md5(json)[:8] :", hashlib.md5(meta[js:je]).hexdigest()[:16])
print("md5(hdr+json)[:8]:", hashlib.md5(meta[:je]).hexdigest()[:16])
print()
for name in ("official", "tampered_meta", "wrong_device", "crafted_full", "no_metadata"):
    rc, out = run("-i", u + "/meta_" + name, share + "/%s.bin" % name)
    print("fwtool -i on %-14s rc=%d out=%r" % (name, rc, out[:120]))
# rebuild: use the VENDOR fwtool to append the extracted metadata to the metadata-less image
import shutil
shutil.copy(share + "/no_metadata.bin", u + "/restamped.bin")
rc, out = run("-I", u + "/meta_official", u + "/restamped.bin")
new = open(u + "/restamped.bin", "rb").read()
print("\nvendor 'fwtool -I meta.json restamped.bin' rc=%d out=%r" % (rc, out[:120]))
print("restamped size=%d (vendor image size=%d); appended block identical to vendor block: %s" % (len(new), len(orig), new[0xA40000:] == meta))
print("appended block hex head:", new[0xA40000:0xA40000+24].hex(), "... tail:", new[-20:].hex())
print("restamped[:0xA40000] == vendor[:0xA40000]: %s" % (new[:0xA40000] == orig[:0xA40000]))
# second copy so the attacker flow can be repeated
shutil.copy(u + "/restamped.bin", share + "/restamped.bin")
