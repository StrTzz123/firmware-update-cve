#!/usr/bin/env python3
"""B01-09 - signed-digest rule of the AVM update image, cross-checked with the vendor fwstream.

Usage: python -I signed_digest.py <rootfs_dir> <out.txt> <image> [<image> ...]

For every image prints
  * the `sigcrc=` value that the unmodified vendor /usr/bin/fwstream computes
    (qemu-arm, user mode) over the image,
  * MD5 of the raw file,
  * MD5 over the file with the 512-byte tar block of ./var/signature zeroed (the rule
    fwstream follows, see fwstream_hash_probe.py),
  * the result of the vendor RSA verification of ./var/signature with
    /etc/avm_firmware_public_key1..3 done in Python (sig ** e mod n).
"""
import hashlib
import os
import subprocess
import sys

rootfs, outp, images = sys.argv[1], sys.argv[2], sys.argv[3:]
DIAG = bytes.fromhex("3020300c06082a864886f70d020505000410")  # DigestInfo(MD5)


def members(b):
    res, off = [], 0
    while off + 512 <= len(b):
        h = b[off:off + 512]
        if h == b"\0" * 512:
            break
        name = h[:100].split(b"\0")[0].decode()
        size = int(h[124:136].split(b"\0")[0] or b"0", 8)
        res.append((name, off, off + 512, size))
        off += 512 + ((size + 511) // 512) * 512
    return {n: (h, d, s) for n, h, d, s in res}, off


keys = {}
for i in range(1, 10):
    p = os.path.join(rootfs, "etc", "avm_firmware_public_key%d" % i)
    if os.path.lexists(p):
        f = open(p).read().split()
        keys["key%d" % i] = (int(f[0], 16), int(f[1], 16))

md5 = lambda x: hashlib.md5(x).hexdigest()
lines = []
for img in images:
    b = open(img, "rb").read()
    mem, end = members(b)
    h, d, s = mem["./var/signature"]
    sig = b[d:d + s]
    blk_end = d + ((s + 511) // 512) * 512        # end of the member's data block
    zeroed = b[:h] + b"\0" * (blk_end - h) + b[blk_end:]   # signature tar block (header+data+pad) zeroed
    r = subprocess.run(["qemu-arm", "-L", rootfs, os.path.join(rootfs, "usr/bin/fwstream"), "0", "0", "1048576", "/dev/null"],
                       stdin=open(img, "rb"), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600)
    res = [l for l in r.stderr.decode("latin1").splitlines() if l.startswith("total=")]
    fw_crc = res[0].split("sigcrc=")[1] if res else "?"
    no_sig = md5(zeroed)
    verified = []
    for kn, (n, e) in keys.items():
        m = pow(int.from_bytes(sig, "big"), e, n).to_bytes(128, "big")
        pad_end = m.find(b"\0", 2)
        if m[:2] == b"\x00\x01" and m[2:pad_end] == b"\xff" * (pad_end - 2) and m[pad_end + 1:pad_end + 1 + len(DIAG)] == DIAG:
            verified.append("%s (signed digest %s%s)" % (kn, m[pad_end + 1 + len(DIAG):].hex(),
                                                        " == fwstream sigcrc" if m[pad_end + 1 + len(DIAG):].hex() == fw_crc else " != fwstream sigcrc"))
    lines.append("image: %s  (%d bytes, sha256 %s)" % (os.path.basename(img), len(b), hashlib.sha256(b).hexdigest()))
    lines.append("  vendor fwstream (qemu-arm):            %s" % (res[0] if res else "(no result line)"))
    lines.append("  python md5(raw file):                  %s" % md5(b))
    lines.append("  python md5(file, signature tar block zeroed): %s  %s" % (no_sig, "== fwstream sigcrc" if no_sig == fw_crc else "!= fwstream sigcrc"))
    lines.append("  RSA-1024 PKCS#1 v1.5 / DigestInfo(MD5) check of ./var/signature against the device keys: %s"
                 % ("VERIFIED by " + ", ".join(verified) if verified else "no key verifies"))
    lines.append("")
txt = "\n".join(lines) + "\n"
open(outp, "w").write(txt)
print(txt, end="")
