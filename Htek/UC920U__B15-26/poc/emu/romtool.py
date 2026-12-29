#!/usr/bin/env python3
"""B15-26 Htek UC920U .rom container: inspect / tamper / forge (stdlib only).

Layout, recovered from the firmware's own gate in /usr/bin/voip
(UpgradeImpl_CheckRomFile 0x18de64 -> hl_common_file_check 0x4a8bd8 / calcAddValue 0x4a8a00):

  0x000  4   length word: big-endian file_len/2; the device reads it little-endian as w and
              expects expected_len(w) == file size, expected_len(w) =
                  ((((w ^ ror(w,16)) >> 8) & ~0xff00) ^ ror(w,8)) << 1
  0x004  2   16-bit additive checksum; the big-endian u16 sum of all file_len/2 words must be 0
  0x006  2   constant 0x022a
  0x010  16  image name ("fw920U.rom")
  0x020  ..  efile_list index, 30-byte entries: >u32 off/2, >u32 len/2, 22-byte name
  0x3e0  16  version string
  0x3f0  16  MD5 of the whole file, computed with bytes[4:8] := f5cabcbc (LE) and
              bytes[0x3f0:0x400] := b2cecafd09cac7b7f1ccf9caac09b7e2   (two fixed constants)

Nothing in the format is keyed: length word, checksum and digest can all be recomputed by
anyone.  Commands:

  inspect <rom>
  flip    <rom> <out> <offset>              flip one payload byte, leave the header untouched
  rechecksum <rom> <out>                    rebalance only the 16-bit sum (stored MD5 stays stale)
  forge   <rom> <out> <name>=<file> [...]   rebuild the container with replaced members and
                                            a fully recomputed header (length / checksum / MD5)
"""
import hashlib
import struct
import sys

MASK = 0xFFFFFFFF
DIGEST_BLANK_WORD = 0xF5CABCBC            # written over bytes[4:8] before hashing
DIGEST_BLANK16 = bytes.fromhex("b2cecafd09cac7b7f1ccf9caac09b7e2")   # written over bytes[0x3f0:0x400]
HEAD = 0x400
ENTRY = 30


def ror(v, n):
    return ((v >> n) | (v << (32 - n))) & MASK


def expected_len(w):
    return ((((w ^ ror(w, 16)) >> 8) & ~0xFF00 & MASK) ^ ror(w, 8)) << 1 & MASK


def addsum16(data):
    return sum(struct.unpack_from(">%dH" % (len(data) // 2), data)) & 0xFFFF


def digest(data):
    buf = bytearray(data)
    struct.pack_into("<I", buf, 4, DIGEST_BLANK_WORD)
    buf[0x3F0:0x400] = DIGEST_BLANK16
    return hashlib.md5(bytes(buf)).digest()


def parse(d):
    entries = []
    for i in range(0x20, 0x1F0 - ENTRY + 1, ENTRY):
        off, n, name = struct.unpack_from(">II22s", d, i)
        name = name.rstrip(b"\0")
        if not name.strip(b"\0"):
            break
        entries.append([name.decode(), off * 2, n * 2])
    sizes = {}
    for name, off, n in entries:
        if name == "file_list":
            for line in d[off:off + n].decode().splitlines():
                k, _, v = line.partition(" size:")
                sizes[k] = int(v)
    return entries, sizes


def seal(data):
    """Write length word, additive checksum and MD5 for the given container."""
    assert len(data) % 2 == 0, "container length must be even"
    data[0:4] = struct.pack(">I", len(data) // 2)
    # digest first: digest() itself blanks bytes[4:8] and bytes[0x3f0:0x400] before hashing,
    # so the checksum written into bytes[4:6] afterwards cannot invalidate the MD5
    data[0x3F0:0x400] = digest(data)
    struct.pack_into(">H", data, 4, 0)
    struct.pack_into(">H", data, 4, (-addsum16(data)) & 0xFFFF)
    assert addsum16(data) == 0 and digest(data) == data[0x3F0:0x400]
    return data


def rechecksum(d):
    """Only rebalance the 16-bit sum; length word and stored MD5 are left alone."""
    struct.pack_into(">H", d, 4, 0)
    struct.pack_into(">H", d, 4, (-addsum16(d)) & 0xFFFF)
    return d


def forge(src, replacements):
    d = bytearray(src)
    entries, sizes = parse(src)
    members = [(n, d[o:o + sizes.get(n, ln)]) for n, o, ln in entries if n != "file_list"]
    members = [(n, replacements.get(n, body)) for n, body in members]
    body_txt = "".join(f"{n} size:{len(body)}\n" for n, body in members).encode()
    layout = [("file_list", body_txt)] + members
    head = bytearray(src[:HEAD])
    head[0x20:0x1F0] = bytes(0x1F0 - 0x20)
    head[0x3F0:0x400] = bytes(16)
    out = bytearray(head)
    pos = HEAD
    for idx, (name, body) in enumerate(layout):
        if pos % 2:
            out.append(0)
            pos += 1
        stored = len(body) + (len(body) % 2)
        struct.pack_into(">II22s", out, 0x20 + idx * ENTRY, pos // 2, stored // 2, name.encode()[:22])
        out += body + bytes(stored - len(body))
        pos += stored
    if pos % 2:
        out.append(0)
    return seal(out)


def inspect(path):
    d = open(path, "rb").read()
    w = struct.unpack_from("<I", d, 0)[0]
    n = expected_len(w)
    ok = n == len(d) and addsum16(d[:n]) == 0 and digest(d[:n]) == d[0x3F0:0x400]
    print(f"file      : {path.split('/')[-1]}  size={len(d)}  sha256={hashlib.sha256(d).hexdigest()}")
    print(f"length    : head[0:4]={d[:4].hex()} -> expected_len={n}  real={len(d)}  {'OK' if n == len(d) else 'MISMATCH'}")
    print(f"addsum16  : 0x{addsum16(d[:n]):04x} (must be 0x0000)  {'OK' if addsum16(d[:n]) == 0 else 'MISMATCH'}")
    print(f"md5       : stored={d[0x3F0:0x400].hex()}  computed={digest(d[:n]).hex()}  {'OK' if digest(d[:n]) == d[0x3F0:0x400] else 'MISMATCH'}")
    print(f"version   : {d[0x3E0:0x3F0].rstrip(bytes([0])).decode(errors='replace')}")
    for name, off, ln in parse(d)[0]:
        body = d[off:off + parse(d)[1].get(name, ln)]
        print(f"member    : {name:17} offset={off:9} size={len(body):9} sha256={hashlib.sha256(body).hexdigest()[:32]}")
    print(f"gate      : {'PASS (length + checksum + MD5 all valid)' if ok else 'FAIL'}")


if __name__ == "__main__":
    cmd, src = sys.argv[1], sys.argv[2]
    if cmd == "inspect":
        inspect(src)
    elif cmd == "flip":
        d = bytearray(open(src, "rb").read())
        off = int(sys.argv[4], 0)
        print(f"flipped byte at 0x{off:x}: {d[off]:02x} -> {d[off] ^ 0xff:02x} (header left untouched)")
        d[off] ^= 0xFF
        open(sys.argv[3], "wb").write(d)
    elif cmd == "rechecksum":
        d = rechecksum(bytearray(open(src, "rb").read()))
        open(sys.argv[3], "wb").write(d)
        print(f"rebalanced the checksum halfword at 0x04 (length word and stored MD5 left untouched) -> {sys.argv[3].split('/')[-1]}")
    elif cmd == "forge":
        repl = {}
        for a in sys.argv[4:]:
            k, _, v = a.partition("=")
            repl[k] = open(v, "rb").read()
            print(f"replaced member {k}: {len(repl[k])} bytes from {v.split('/')[-1]}")
        out = forge(open(src, "rb").read(), repl)
        open(sys.argv[3], "wb").write(out)
        print(f"wrote {sys.argv[3].split('/')[-1]} ({len(out)} bytes) with recomputed length word / checksum / MD5")
