#!/usr/bin/env python3
"""Static re-verification for B03-16 (read-only; prints evidence with offsets).

usage: python3 -I static_verify.py <firmware.bin> <rootfs_dir>
"""
import hashlib
import json
import re
import struct
import sys

fw, rootfs = sys.argv[1], sys.argv[2]

# ---------- 1. firmware identity + trailer ----------
data = open(fw, "rb").read()
print("[firmware] size", len(data), "sha256", hashlib.sha256(data).hexdigest())
tail = data[-4096:]
i = tail.find(b'{"supported_devices"')
print("[trailer] metadata JSON offset 0x%08x" % (len(data) - len(tail) + i))
blob = tail[i:]
j = blob.find(b"\x00")
print("[trailer] metadata:", blob[:j if j > 0 else 400].decode("utf-8", "replace"))
# fwtool trailer: 8 magic bytes then 9 x uint32 (metadata size .. ) = 44 bytes
tr = data[-44:]
magic = tr[:8]
vals = struct.unpack(">9I", tr[8:])
print("[trailer] magic", magic.hex(), "fields", [hex(v) for v in vals])
msize, mstart = vals[7], vals[8]
print("[trailer] metadata size %d at 0x%08x; json at that offset: %r" % (msize, mstart, data[mstart:mstart + msize][:120]))

# ---------- 2. fwupdated binary ----------
b = open(rootfs + "/sbin/fwupdated", "rb").read()
print("\n[fwupdated] size", len(b), "sha256", hashlib.sha256(b).hexdigest(), "ELF", b[:4] == b"\x7fELF")
# map file offset -> vaddr using program headers
e_phoff = struct.unpack_from("<Q", b, 0x20)[0]
e_phentsize, e_phnum = struct.unpack_from("<HH", b, 0x36)
segs = []
for n in range(e_phnum):
    p_type, p_flags, p_off, p_vaddr, _pa, p_filesz, p_memsz, _al = struct.unpack_from("<IIQQQQQQ", b, e_phoff + n * e_phentsize)
    if p_type == 1:
        segs.append((p_off, p_vaddr, p_filesz))
        print("[fwupdated] PT_LOAD off=0x%06x vaddr=0x%06x filesz=0x%06x flags=%d" % (p_off, p_vaddr, p_filesz, p_flags))


def va(off):
    for o, v, s in segs:
        if o <= off < o + s:
            return off - o + v
    return None


need = [
    b"/usr/bin/fwtool -i %s.signature %s",
    b"jsonfilter -i %s.signature -e '@.version.customid'",
    b'sysupgrade -F /tmp/fwupdate.bin',
    b"http://update.snr.systems/update.xml",
    b"Bad Magic Number",
    b"Bad Image checksum",
    b"Bad Model",
    b"Big Image",
]
for s in need:
    k = b.find(s)
    while k != -1:
        end = b.find(b"\x00", k)
        full = b[k:end]
        print("[fwupdated] file off 0x%06x  vaddr 0x%06x  %r" % (k, va(k) or 0, full[:140]))
        k = b.find(s, k + 1)
        if s.startswith(b"Bad"):
            break
print("[fwupdated] 'signature' occurrences:", len(re.findall(rb"signature", b)))
for m in re.finditer(rb"[\x20-\x7e]{0,80}signature[\x20-\x7e]{0,80}", b):
    print("   ", hex(m.start()), m.group(0)[:200])
# crypto library hints in dynamic section
dyn = re.findall(rb"lib[a-zA-Z0-9_+.-]*\.so[.0-9]*", b)
print("[fwupdated] DT_NEEDED names:", sorted(set(x.decode() for x in dyn)))
for kw in (b"openssl", b"mbedtls", b"wolfssl", b"ucert", b"usign", b"RSA", b"ecdsa", b"sha256", b"SHA256", b"verify_signature"):
    print("[fwupdated] keyword %-18s count=%d" % (kw.decode(), b.count(kw)))

# ---------- 3. FIT kernel: signature nodes? ----------
k = open(sys.argv[3], "rb").read() if len(sys.argv) > 3 else None
if k:
    print("\n[kernel FIT] magic", k[:4].hex(), "size", len(k))
    for kw in (b"signature", b"signatures", b"signature-1", b"hashed-nodes", b"key-name-hint", b"rsa", b"keys"):
        print("[kernel FIT] keyword %-16s count=%d" % (kw.decode(), k.count(kw)))
