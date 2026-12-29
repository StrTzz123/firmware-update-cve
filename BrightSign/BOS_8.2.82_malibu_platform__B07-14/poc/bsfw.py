#!/usr/bin/env python3
"""BrightSign .bsfw archive helpers for CVE report B07-14 (stdlib only).

The .bsfw container is a plain SysV `ar` archive.  /usr/bin/check-for-update
(FirmwareUpdate::ArchiveHasher::OnFile @ 0x428228) computes

    SHA-256( concat over every member whose name does not start with "hash_"/"sig_"
             of  b"\\n<" + name + b">\\n\\n" + content )

and compares it with the member `hash_sha256v`; the members `sig_*` hold raw
RSA-2048 PKCS#1 v1.5 signatures over that digest by one of the public keys
embedded in the binary.

Usage:
    bsfw.py members <file.bsfw>              # list members (name, ar header offset, size, sha256)
    bsfw.py digest  <file.bsfw>              # recompute the framed digest and compare with hash_sha256v
    bsfw.py verify  <file.bsfw> <check-for-update>   # digest + RSA signature check with the embedded keys
    bsfw.py extract <file.bsfw> <outdir>     # extract all members
    bsfw.py keys    <check-for-update>       # list RSA public keys embedded in the binary
"""
import hashlib
import os
import re
import struct
import sys

SKIP_PREFIXES = ("hash_", "sig_")


# ---------------------------------------------------------------- ar container
def read_ar(path):
    """Return [(name, header_offset, data)] for a SysV ar archive."""
    with open(path, "rb") as f:
        blob = f.read()
    if blob[:8] != b"!<arch>\n":
        raise ValueError("%s: not an ar archive" % path)
    off, members = 8, []
    while off + 60 <= len(blob):
        hdr = blob[off:off + 60]
        if hdr[58:60] != b"`\n":
            raise ValueError("bad member header at 0x%x" % off)
        name = hdr[0:16].decode("ascii").rstrip().rstrip("/")   # GNU style "name/"
        size = int(hdr[48:58])
        data = blob[off + 60:off + 60 + size]
        members.append((name, off, data))
        off += 60 + size + (size & 1)
    return members


def ar_member(name, data):
    hdr = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name + "/", 0, 0, 0, "644", len(data))
    out = hdr.encode("ascii") + data
    if len(data) & 1:
        out += b"\n"                      # ar members are 2-byte aligned
    return out


def build_ar(members):
    return b"!<arch>\n" + b"".join(ar_member(n, d) for n, d in members)


# ---------------------------------------------------------------- digests
def framed_digest(members):
    """Digest computed by check-for-update (hash_sha256v)."""
    md = hashlib.sha256()
    for name, _off, data in members:
        if name.startswith(SKIP_PREFIXES):
            continue
        md.update(b"\n<" + name.encode() + b">\n\n")
        md.update(data)
    return md.digest()


def legacy_digest(members):
    """Old digest (hash_sha256): plain concatenation of the payload members."""
    md = hashlib.sha256()
    for name, _off, data in members:
        if name.startswith(SKIP_PREFIXES):
            continue
        md.update(data)
    return md.digest()


def member_dict(members):
    return {m[0]: m[-1] for m in members}


# ---------------------------------------------------------------- embedded keys
def elf_va_to_off(elf, va):
    """Translate a virtual address to a file offset using the PT_LOAD headers."""
    e_phoff = struct.unpack_from("<Q", elf, 0x20)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", elf, 0x36)
    for i in range(e_phnum):
        p_type, p_flags, p_offset, p_vaddr, _pa, p_filesz = struct.unpack_from(
            "<IIQQQQ", elf, e_phoff + i * e_phentsize)
        if p_type == 1 and p_vaddr <= va < p_vaddr + p_filesz:
            return va - p_vaddr + p_offset
    raise ValueError("va 0x%x not mapped" % va)


def elf_off_to_va(elf, off):
    e_phoff = struct.unpack_from("<Q", elf, 0x20)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", elf, 0x36)
    for i in range(e_phnum):
        p_type, p_flags, p_offset, p_vaddr, _pa, p_filesz = struct.unpack_from(
            "<IIQQQQ", elf, e_phoff + i * e_phentsize)
        if p_type == 1 and p_offset <= off < p_offset + p_filesz:
            return off - p_offset + p_vaddr
    return None


def parse_sexp_pubkey(text):
    """Minimal reader for (10:public-key(3:rsa(1:n257:...)(1:e3:...)))."""
    pos = [0]

    def token():
        i = text.index(b":", pos[0])
        n = int(text[pos[0]:i])
        pos[0] = i + 1 + n
        return text[i + 1:i + 1 + n]

    vals = []
    while pos[0] < len(text):
        c = text[pos[0]:pos[0] + 1]
        if c == b"(" or c == b")":
            pos[0] += 1
        else:
            vals.append(token())            # public-key, rsa, n, <modulus>, e, <exponent>
    n_bytes = vals[vals.index(b"n") + 1]
    e_bytes = vals[vals.index(b"e") + 1]
    return int.from_bytes(n_bytes, "big"), int.from_bytes(e_bytes, "big")


def embedded_keys(cfu_path):
    """All gcrypt s-expression RSA public keys embedded in the binary."""
    with open(cfu_path, "rb") as f:
        elf = f.read()
    keys = []
    for m in re.finditer(re.escape(b"(10:public-key(3:rsa(1:n"), elf):
        start = m.start()
        end = elf.index(b")\x00", start) + 1       # s-expression is NUL terminated
        n, e = parse_sexp_pubkey(elf[start:end])
        keys.append({"va": elf_off_to_va(elf, start), "off": start,
                     "len": end - start, "n": n, "e": e})
    return keys


def pkcs1_v15_verify(n, e, sig, digest):
    """RSASSA-PKCS1-v1_5 verification of a SHA-256 DigestInfo (returns bool)."""
    k = (n.bit_length() + 7) // 8
    if len(sig) != k:
        return False
    em = pow(int.from_bytes(sig, "big"), e, n).to_bytes(k, "big")
    digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + digest
    return em == b"\x00\x01" + b"\xff" * (k - 3 - len(digest_info)) + b"\x00" + digest_info


# ---------------------------------------------------------------- CLI
def fmt_members(members):
    lines = ["%-16s %12s %12s  %s" % ("member", "ar_hdr_off", "size", "sha256")]
    for name, off, data in members:
        lines.append("%-16s %12d %12d  %s" % (name, off, len(data), hashlib.sha256(data).hexdigest()))
    return lines


def cmd_members(path):
    members = read_ar(path)
    print("\n".join(fmt_members(members)))
    print("members=%d" % len(members))


def cmd_digest(path):
    members = read_ar(path)
    d = member_dict(members)
    got = framed_digest(members).hex()
    want = d["hash_sha256v"].decode().strip()
    covered = [m[0] for m in members if not m[0].startswith(SKIP_PREFIXES)]
    skipped = [m[0] for m in members if m[0].startswith(SKIP_PREFIXES)]
    print("members covered by the digest (%d): %s" % (len(covered), ", ".join(covered)))
    print("members excluded from the digest : %s" % ", ".join(skipped))
    print("hash_sha256v stored in archive   : %s" % want)
    print("framed digest recomputed         : %s" % got)
    if "hash_sha256" in d:
        legacy_stored = d["hash_sha256"].decode().strip()
        legacy_state = "MATCH" if legacy_stored == legacy_digest(members).hex() else "MISMATCH"
    else:
        legacy_stored, legacy_state = "(no hash_sha256 member)", "not present"
    print("legacy concat digest (hash_sha256): stored %s recomputed %s -> %s" % (
        legacy_stored, legacy_digest(members).hex(), legacy_state))
    print("FRAMED DIGEST %s" % ("MATCH" if got == want else "MISMATCH"))
    return 0 if got == want else 1


def cmd_keys(cfu):
    for i, k in enumerate(embedded_keys(cfu)):
        print("key[%d] @ VA 0x%x (file 0x%x, %d bytes): RSA-%d e=%d n=%x" % (
            i, k["va"], k["off"], k["len"], k["n"].bit_length(), k["e"], k["n"]))


def cmd_verify(path, cfu):
    members = read_ar(path)
    d = member_dict(members)
    fd, ld = framed_digest(members), legacy_digest(members)
    print("archive: %s" % os.path.basename(path))
    print("framed digest   : %s (stored hash_sha256v %s)" % (fd.hex(), d.get("hash_sha256v", b"?").decode().strip()))
    print("legacy digest   : %s (stored hash_sha256 %s)" % (
        ld.hex(), d.get("hash_sha256", b"(no hash_sha256 member)").decode().strip()))
    keys = embedded_keys(cfu)
    sigs = sorted(n for n in d if n.startswith("sig_"))
    if not sigs:
        print("signature members: NONE -> archive is unsigned")
        return 2
    for s in sigs:
        ok = []
        for i, k in enumerate(keys):
            if pkcs1_v15_verify(k["n"], k["e"], d[s], fd):
                ok.append("key[%d] over framed digest" % i)
            if pkcs1_v15_verify(k["n"], k["e"], d[s], ld):
                ok.append("key[%d] over legacy digest" % i)
        print("%-8s RSA-2048 PKCS#1 v1.5: %s" % (s, "; ".join(ok) if ok else "does NOT verify with any embedded key"))
    return 0


def cmd_extract(path, outdir):
    os.makedirs(outdir, exist_ok=True)
    for name, _off, data in read_ar(path):
        with open(os.path.join(outdir, name), "wb") as f:
            f.write(data)
    print("extracted to %s" % outdir)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "members":
        cmd_members(argv[2])
    elif cmd == "digest":
        return cmd_digest(argv[2])
    elif cmd == "keys":
        cmd_keys(argv[2])
    elif cmd == "verify":
        return cmd_verify(argv[2], argv[3])
    elif cmd == "extract":
        cmd_extract(argv[2], argv[3])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
