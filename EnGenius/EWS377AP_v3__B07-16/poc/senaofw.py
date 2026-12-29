#!/usr/bin/env python3
"""Pack / unpack helper for the keyless Senao/EnGenius firmware container (B07-16, EWS377AP v3).

Container layout (public, documented by OpenWrt firmware-utils src/mksenaofw.c, commit ee373272):

    0x00  u32 head            0x04 u32 vendor_id      0x08 u32 product_id
    0x0c  char version[16]    0x1c u32 firmware_type  0x20 u32 filesize (payload length)
    0x24 u32 zero             0x28 u8  md5sum[16]  <- plain MD5 of the *decoded* payload
    0x38  pad[32]             0x58 u32 chksum (byte sum of the header + capwap header)
    0x5c u32 magic (0x12345678)  <- XOR keystream byte i = (magic >> (i % 8)) & 0xff
    0x60  capwap header (firmware_type == 0 only): mod, sku, firmware_ver[3], datecode,
          capwap_ver[3], model_size, model[]       -> header ends at 0x92 for this image
    0x92  payload XOR keystream (payload = U-Boot FIT)

Nothing in the container is keyed: MD5, the byte-sum and the XOR stream are all computable by
anyone, so a modified payload can simply be re-wrapped with a valid header.

Sub-commands:
  decode  <in.bin> <out.payload>              strip + XOR-decode, verify MD5 / byte-sum
  encode  <payload> <out.bin> --hdr <orig>    wrap payload with orig header fields, new MD5/sum
  fit     <payload>                           list FIT images, check hash@1 crc32 values
  fit-patch-hash <payload> <node> <offset> <length>   recompute hash@1/value of <node>
"""
import argparse
import hashlib
import struct
import sys
import zlib
from pathlib import Path

HDR_LEN = 0x60
CW_LEN = 40
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


def u32(b, o):
    return struct.unpack_from('>I', b, o)[0]


def parse_header(b):
    h = dict(head=u32(b, 0x00), vendor_id=u32(b, 0x04), product_id=u32(b, 0x08),
             version=bytes(b[0x0c:0x1c]).split(b'\0')[0].decode('latin1'),
             firmware_type=u32(b, 0x1c), filesize=u32(b, 0x20), zero=u32(b, 0x24),
             md5sum=bytes(b[0x28:0x38]).hex(), chksum=u32(b, 0x58), magic=u32(b, 0x5c))
    n = HDR_LEN
    if h['firmware_type'] == 0:
        cw = dict(mod=bytes(b[0x60:0x64]).split(b'\0')[0].decode('latin1'), sku=u32(b, 0x64),
                  firmware_ver=[u32(b, 0x68 + 4 * i) for i in range(3)], datecode=u32(b, 0x74),
                  capwap_ver=[u32(b, 0x78 + 4 * i) for i in range(3)], model_size=u32(b, 0x84))
        m = cw['model_size']
        cw['model'] = bytes(b[HDR_LEN + CW_LEN:HDR_LEN + CW_LEN + m]).decode('latin1')
        h['capwap'] = cw
        n = HDR_LEN + CW_LEN + m
    h['header_len'] = n
    return h


def header_sum(hdr):
    """mksenaofw: chksum = sum(header[0:0x60] with chksum field still 0) + sum(capwap header)."""
    return (sum(hdr[0:0x58]) + sum(hdr[0x5c:0x60]) + sum(hdr[HDR_LEN:])) & 0xffffffff


def xor_stream(data, magic):
    key = bytes((magic >> (i % 8)) & 0xff for i in range(8))
    reps = (len(data) + 7) // 8
    ks = (key * reps)[:len(data)]
    return (int.from_bytes(data, 'little') ^ int.from_bytes(ks, 'little')).to_bytes(len(data), 'little')


def decode(blob):
    h = parse_header(blob)
    payload = xor_stream(blob[h['header_len']:], h['magic'])[:h['filesize']]
    return h, payload


def encode(payload, hdr_template):
    h = parse_header(hdr_template)
    hdr = bytearray(hdr_template[:h['header_len']])
    hdr[0x20:0x24] = struct.pack('>I', len(payload))
    hdr[0x28:0x38] = hashlib.md5(payload).digest()
    hdr[0x58:0x5c] = b'\0' * 4
    hdr[0x58:0x5c] = struct.pack('>I', header_sum(hdr))
    return bytes(hdr) + xor_stream(payload, h['magic'])


def fit_walk(data):
    """Yield (node_path, prop, value, value_offset_in_data) for a FIT with inline data."""
    assert u32(data, 0) == 0xd00dfeed, 'not a FIT (bad magic)'
    p, strings = u32(data, 8), u32(data, 12)
    stack, out = [], []
    while p < len(data):
        tok = u32(data, p)
        p += 4
        if tok == FDT_BEGIN_NODE:
            end = data.index(b'\0', p)
            stack.append(data[p:end].decode())
            p = end + 1
        elif tok == FDT_END_NODE:
            stack.pop()
        elif tok == FDT_PROP:
            n, idx = u32(data, p), strings + u32(data, p + 4)
            p += 8
            key = data[idx:data.index(b'\0', idx)].decode()
            out.append(('/'.join(stack), key, data[p:p + n], p))
            p += n
        elif tok == FDT_END:
            break
        elif tok != FDT_NOP:
            raise ValueError('bad FDT token %d at %d' % (tok, p - 4))
        p = (p + 3) & ~3
    return out


def fit_images(data):
    imgs = {}
    for node, key, val, off in fit_walk(data):
        name = node.split('/')[-1]
        if key == 'data' and name not in ('hash@1',):
            imgs.setdefault(node, {})['data'] = (off, len(val))
        elif key in ('algo', 'value', 'description', 'type') and '/hash' in node:
            imgs.setdefault(node.rsplit('/', 1)[0], {}).setdefault(key, []).append(val)
        elif key == 'description' and '/images/' in node:
            imgs.setdefault(node, {})['description'] = val.rstrip(b'\0').decode('latin1', 'replace')
    return imgs


def cmd_decode(a):
    blob = Path(a.infile).read_bytes()
    h, payload = decode(blob)
    md5 = hashlib.md5(payload).digest().hex()
    for k, v in h.items():
        print('%-13s %s' % (k, v))
    print('header bytes %d, file %d, payload %d' % (h['header_len'], len(blob), len(payload)))
    print('header md5sum     ', h['md5sum'])
    print('md5(decoded payload)', md5, 'MATCH' if md5 == h['md5sum'] else 'MISMATCH')
    hs = header_sum(blob[:h['header_len']])
    print('header byte-sum  stored 0x%x; OpenWrt mksenaofw formula gives 0x%x (%s); the device decoder does not check this field'
          % (h['chksum'], hs, 'same' if hs == h['chksum'] else 'vendor value differs'))
    Path(a.outfile).write_bytes(payload)
    print('wrote', a.outfile)


def cmd_encode(a):
    payload = Path(a.infile).read_bytes()
    hdr = Path(a.hdr).read_bytes()
    out = encode(payload, hdr)
    Path(a.outfile).write_bytes(out)
    print('wrote %s (%d bytes), md5 %s, sha256 %s' % (
        a.outfile, len(out), hashlib.md5(payload).hexdigest(), hashlib.sha256(out).hexdigest()))


def cmd_fit(a):
    data = Path(a.infile).read_bytes()
    print('FIT magic 0x%08x totalsize %d (file %d)' % (u32(data, 0), u32(data, 4), len(data)))
    for node, inf in fit_images(data).items():
        if 'data' not in inf:
            continue
        off, n = inf['data']
        crc = zlib.crc32(data[off:off + n])
        stored = inf.get('value', [b''])[0]
        stored_hex = stored.hex() if stored else '-'
        ok = (stored == struct.pack('>I', crc))
        print('%s\n  description %s\n  data offset %d length %d\n  hash algo %s stored %s crc32(data) %08x %s' % (
            node, inf.get('description'), off, n,
            [x.rstrip(b'\0').decode() for x in inf.get('algo', [])], stored_hex, crc,
            'MATCH' if ok else 'MISMATCH'))
        sig = [k for k in inf if k not in ('data', 'description', 'algo', 'value', 'type')]
        print('  other keys: %s' % sig)


def cmd_fit_patch_hash(a):
    path = Path(a.infile)
    data = bytearray(path.read_bytes())
    off, n = a.offset, a.length
    crc = zlib.crc32(data[off:off + n])
    hits = 0
    for node, key, val, poff in fit_walk(bytes(data)):
        if key == 'value' and node == a.node and len(val) == 4:
            print('%s value @%d %s -> %08x' % (node, poff, val.hex(), crc))
            data[poff:poff + 4] = struct.pack('>I', crc)
            hits += 1
    if hits != 1:
        sys.exit('expected exactly one value property under %s, found %d' % (a.node, hits))
    path.write_bytes(bytes(data))
    print('patched in place:', path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('decode')
    p.add_argument('infile')
    p.add_argument('outfile')
    p.set_defaults(fn=cmd_decode)
    p = sp.add_parser('encode')
    p.add_argument('infile')
    p.add_argument('outfile')
    p.add_argument('--hdr', required=True, help='original .bin whose header fields are reused')
    p.set_defaults(fn=cmd_encode)
    p = sp.add_parser('fit')
    p.add_argument('infile')
    p.set_defaults(fn=cmd_fit)
    p = sp.add_parser('fit-patch-hash')
    p.add_argument('infile')
    p.add_argument('node')
    p.add_argument('offset', type=int)
    p.add_argument('length', type=int)
    p.set_defaults(fn=cmd_fit_patch_hash)
    a = ap.parse_args()
    a.fn(a)


if __name__ == '__main__':
    main()
