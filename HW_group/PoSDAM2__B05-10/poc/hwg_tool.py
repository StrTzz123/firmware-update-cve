#!/usr/bin/env python3
"""HW group .hwg container tool (B05-10, PoSDAM2 3.9.1 / posdam2_3-9-1-7215.hwg).

The .hwg file is the flash content obfuscated with a fixed, key-less keystream:

    cipher[i] = plain[i] XOR ((0x52 + 7 * i) mod 256)        i = offset in the file

There is no header magic, length field, checksum, manifest or signature around it:
every byte of the file (including the trailing 0x1A padding) goes through the same
transform, so anything that is re-encoded with the formula is structurally
indistinguishable from a vendor build.

usage:
  hwg_tool.py decode <in.hwg> <out.bin>
  hwg_tool.py encode <in.bin> <out.hwg>
  hwg_tool.py forge  <in.hwg> <out.hwg> <offset_hex> <hex bytes>     # patch plain, re-encode
  hwg_tool.py info   <file.hwg|bin>
"""
import hashlib
import sys


def keystream_i(i: int) -> int:
    return (0x52 + 7 * i) & 0xFF


def transform(buf: bytes) -> bytes:
    # XOR is its own inverse: the same routine decodes and encodes.
    return bytes(b ^ ((0x52 + 7 * i) & 0xFF) for i, b in enumerate(buf))


decode = encode = transform


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def info(path: str) -> None:
    raw = open(path, 'rb').read()
    plain = transform(raw)
    print('file          : %s' % path)
    print('size          : %d (0x%x)' % (len(raw), len(raw)))
    print('sha256 (file) : %s' % sha256(raw))
    print('keystream[0:8]: %s' % bytes(keystream_i(i) for i in range(8)).hex(' '))
    print('plain[0:32]   : %s' % plain[:32].hex(' '))
    for off in (0x2FBEE, 0x6BCC8, 0x6BCCD, 0xA395B, 0xB4AC2):
        print('plain[%06x]  : %r' % (off, plain[off:off + 44].split(b'\0')[0]))
    print('0xFF fraction : %.1f%%' % (100.0 * plain.count(0xFF) / len(plain)))


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == 'info':
        info(sys.argv[2])
        return 0
    if cmd in ('decode', 'encode'):
        out = transform(open(sys.argv[2], 'rb').read())
        open(sys.argv[3], 'wb').write(out)
        print('%s -> %s  (%d bytes, sha256 %s)' % (sys.argv[2], sys.argv[3], len(out), sha256(out)))
        return 0
    if cmd == 'forge':
        plain = bytearray(transform(open(sys.argv[2], 'rb').read()))
        off = int(sys.argv[4], 16)
        new = bytes.fromhex(sys.argv[5])
        print('patch plain[%06x]: %s -> %s' % (off, plain[off:off + len(new)].hex(' '), new.hex(' ')))
        plain[off:off + len(new)] = new
        out = transform(bytes(plain))
        open(sys.argv[3], 'wb').write(out)
        # round trip: what the device gets back after its own de-obfuscation
        back = transform(out)
        assert back == bytes(plain)
        print('forged file  : %s (%d bytes, sha256 %s)' % (sys.argv[3], len(out), sha256(out)))
        print('round trip   : decode(forge(x)) == patched plain: OK')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
