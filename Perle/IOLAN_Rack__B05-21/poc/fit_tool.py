#!/usr/bin/env python3
"""B05-21 Perle IOLAN Rack - U-Boot FIT (fit.itb) inspector / forger (stdlib only).

  fit_tool.py list    <fit.itb>              print every node/property, recompute the md5 hashes
  fit_tool.py extract <fit.itb> <outdir>     dump each /images/* data property
  fit_tool.py repack  <orig.itb> <new.itb> --set /images/ramdisk@1/data=@<file> [--set ...]
                      [--update-md5 | --keep-md5]
                                            rebuild the FIT with attacker-chosen sub-images

`repack` keeps every property of the original image except the ones given with --set, so the
result is what an attacker gets from a plain unsigned `mkimage`: no signature node, no key.
"""
import argparse
import hashlib
import struct
import sys
from pathlib import Path

FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


def parse(blob):
    (magic, totalsize, off_struct, off_strings, off_rsv, version, last_comp,
     cpuid, size_strings, size_struct) = struct.unpack_from('>10I', blob, 0)
    if magic != 0xD00DFEED:
        raise SystemExit('not a device tree blob (magic %08x)' % magic)
    if totalsize != len(blob):
        raise SystemExit('totalsize %d != file size %d' % (totalsize, len(blob)))
    strings = blob[off_strings:off_strings + size_strings]
    p, end = off_struct, off_struct + size_struct
    tokens, stack, nodes = [], [], []
    while p < end:
        op = struct.unpack_from('>I', blob, p)[0]
        p += 4
        if op == FDT_BEGIN_NODE:
            q = blob.index(b'\0', p)
            name = blob[p:q].decode()
            p = (q + 4) & ~3
            stack.append(name)
            tokens.append((op, name))
        elif op == FDT_END_NODE:
            stack.pop()
            tokens.append((op, None))
        elif op == FDT_PROP:
            ln, nameoff = struct.unpack_from('>II', blob, p)
            p += 8
            data = blob[p:p + ln]
            p = (p + ln + 3) & ~3
            key = strings[nameoff:strings.index(b'\0', nameoff)].decode()
            path = '/' + '/'.join(n for n in stack if n)
            tokens.append((op, (path, key)))
            nodes.append((path, key, data))
        elif op == FDT_NOP:
            tokens.append((op, None))
        elif op == FDT_END:
            break
        else:
            raise SystemExit('bad token %d at %d' % (op, p - 4))
    rsv, q = [], off_rsv
    while True:
        addr, ln = struct.unpack_from('>QQ', blob, q)
        q += 16
        if addr == 0 and ln == 0:
            break
        rsv.append((addr, ln))
    return dict(blob=blob, off_struct=off_struct, off_strings=off_strings, off_rsv=off_rsv,
                version=version, last_comp=last_comp, cpuid=cpuid, strings=strings,
                tokens=tokens, nodes=nodes, rsv=rsv)


def cstr(b):
    return b[:-1].decode() if b.endswith(b'\0') and all(32 <= x < 127 for x in b[:-1]) else None


def listing(info):
    out = []
    for path, key, data in info['nodes']:
        if key == 'data':
            msg = '<%d bytes>' % len(data)
        else:
            s = cstr(data)
            if s is not None:
                msg = s
            elif len(data) == 4:
                msg = '0x%08x' % struct.unpack('>I', data)[0]
            else:
                msg = data.hex()
        out.append('%s %s %s' % (path, key, msg))
    return out


def hashes(info):
    """stored hash@1 value vs. the real digest of the sibling data property (unkeyed)."""
    props = {}
    for path, key, data in info['nodes']:
        props.setdefault(path, {})[key] = data
    res = []
    for path, kv in props.items():
        if 'data' in kv and (path + '/hash@1') in props:
            hv = props[path + '/hash@1'].get('value')
            algo = props[path + '/hash@1'].get('algo', b'').rstrip(b'\0').decode()
            real = hashlib.new(algo, kv['data']).digest()
            res.append((path, algo, hv.hex(), real.hex(), hv == real))
    return res


def cmd_list(a):
    info = parse(Path(a.fit).read_bytes())
    for line in listing(info):
        print(line)
    print('--- hash@1 values stored in the image vs. real digest of the data property ---')
    for path, algo, stored, real, ok in hashes(info):
        print('%s algo=%s stored=%s actual=%s %s' % (path, algo, stored, real, 'MATCH' if ok else 'MISMATCH'))
    keys = sorted({k for _, k, _ in info['nodes']})
    print('--- property names present in the device tree ---')
    print(', '.join(keys))
    print('signature/key/hashed-nodes property names:',
          [k for k in keys if any(t in k.lower() for t in ('sig', 'key', 'hashed'))] or 'NONE')


def cmd_extract(a):
    info = parse(Path(a.fit).read_bytes())
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    for path, key, data in info['nodes']:
        if key == 'data':
            name = path.rsplit('/', 1)[1]
            (out / name).write_bytes(data)
            print('%s -> %s (%d bytes)' % (path, out / name, len(data)))


def emit(info, setmap):
    strings = bytearray(info['strings'])

    def nameoff(name):
        b = name.encode() + b'\0'
        i = bytes(strings).find(b)
        if i < 0:
            i = len(strings)
            strings.extend(b)
        return i

    st = bytearray()
    idx = 0
    for op, payload in info['tokens']:
        if op in (FDT_NOP, FDT_END):
            continue
        if op == FDT_BEGIN_NODE:
            nb = payload.encode() + b'\0'
            st += struct.pack('>I', op) + nb + b'\0' * (-len(nb) & 3)
        elif op == FDT_END_NODE:
            st += struct.pack('>I', op)
        else:
            path, key = payload
            data = info['nodes'][idx][2]
            idx += 1
            new = setmap.get((path, key), data)
            st += struct.pack('>III', op, len(new), nameoff(key)) + new + b'\0' * (-len(new) & 3)
    st += struct.pack('>I', FDT_END)
    return bytes(st), bytes(strings)


def cmd_repack(a):
    info = parse(Path(a.orig).read_bytes())
    setmap = {}
    for spec in a.set:
        lhs, _, rhs = spec.partition('=')
        path, _, key = lhs.rpartition('/')
        path = '/' + path.lstrip('/')
        new = Path(rhs[1:]).read_bytes() if rhs.startswith('@') else rhs.encode()
        setmap[(path, key)] = new
        print('set %s/%s = %d bytes' % (path, key, len(new)))
    known = {(p, k): d for p, k, d in info['nodes']}
    if a.update_md5:
        for (path, key), new in list(setmap.items()):
            if key == 'data' and (path + '/hash@1', 'value') in known:
                hv = hashlib.md5(new).digest()
                setmap[(path + '/hash@1', 'value')] = hv
                print('set %s/hash@1/value = md5(data) = %s' % (path, hv.hex()))
    st, strings = emit(info, setmap)
    off_rsv, off_struct = info['off_rsv'], info['off_struct']
    rsv = b''.join(struct.pack('>QQ', x, y) for x, y in info['rsv']) + b'\0' * 16
    if off_rsv + len(rsv) > off_struct:
        raise SystemExit('reservation block does not fit')
    newblob = bytearray(info['blob'][:off_struct]) + st + strings
    off_strings = off_struct + len(st)
    struct.pack_into('>10I', newblob, 0, 0xD00DFEED, len(newblob), off_struct, off_strings, off_rsv,
                     info['version'], info['last_comp'], info['cpuid'], len(strings), len(st))
    Path(a.new).write_bytes(bytes(newblob))
    print('wrote %s (%d bytes, original %d)' % (a.new, len(newblob), len(info['blob'])))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list')
    p.add_argument('fit')
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser('extract')
    p.add_argument('fit')
    p.add_argument('outdir')
    p.set_defaults(fn=cmd_extract)
    p = sub.add_parser('repack')
    p.add_argument('orig')
    p.add_argument('new')
    p.add_argument('--set', action='append', default=[], help='/images/<node>/<prop>=<literal> or =@<file>')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--update-md5', action='store_true', help='re-stamp the unkeyed md5 of replaced images')
    g.add_argument('--keep-md5', action='store_true', help='leave the stale md5 values untouched (default)')
    p.set_defaults(fn=cmd_repack)
    a = ap.parse_args()
    a.fn(a)


if __name__ == '__main__':
    sys.exit(main())
