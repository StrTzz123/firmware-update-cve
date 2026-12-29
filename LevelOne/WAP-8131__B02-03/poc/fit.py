#!/usr/bin/env python3
"""FIT (U-Boot flattened image tree) inspector / forger — Python stdlib only.

usage:
  fit.py info  <fit>                      -> tree, images, hash nodes, recomputed digests
  fit.py forge <fit> <out> --patch NAME:OFFSET:HEX [--patch ...] [--desc TEXT]
           Patch bytes inside image data payloads (offset relative to that image's data),
           then re-stamp every crc32 hash node that covers a modified image, fix the outer
           totalsize unchanged (in-place patch), so the image still lists and extracts.
           No signature exists, so nothing else has to be fixed.
"""
import struct, sys, zlib, hashlib

FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9

class Node:
    def __init__(self, name, parent=None):
        self.name = name; self.props = {}; self.children = []; self.parent = parent

    def path(self):
        p = []
        n = self
        while n is not None and n.parent is not None:
            p.append(n.name); n = n.parent
        return '/' + '/'.join(reversed(p))

    def find(self, name):
        for c in self.children:
            if c.name == name: return c
        return None

def parse(b):
    magic, totalsize, off_struct, off_strings, off_rsv, version, last_comp, boot_cpu, size_strings, size_struct = struct.unpack_from('>10I', b, 0)
    assert magic == 0xd00dfeed, 'not FIT'
    strings = b[off_strings:off_strings + size_strings]
    p = off_struct
    root = None; cur = None; stack = []
    prop_list = []  # (node, name, value, struct_offset_of_prop_token)
    while True:
        tok, = struct.unpack_from('>I', b, p)
        if tok == FDT_BEGIN_NODE:
            e = b.index(b'\0', p + 4)
            name = b[p+4:e].decode()
            p = (e + 4) & ~3
            n = Node(name, cur)
            if cur is None: root = n
            else: cur.children.append(n)
            cur = n
            continue
        elif tok == FDT_END_NODE:
            cur = cur.parent
        elif tok == FDT_PROP:
            ln, nameoff = struct.unpack_from('>II', b, p + 4)
            e = strings.index(b'\0', nameoff)
            pn = strings[nameoff:e].decode()
            val = b[p+12:p+12+ln]
            cur.props[pn] = val
            prop_list.append((cur, pn, val, p))
            p = (p + 12 + ln + 3) & ~3
            continue
        elif tok == FDT_NOP:
            pass
        elif tok == FDT_END:
            break
        p += 4
    return dict(totalsize=totalsize, root=root, props=prop_list, off_struct=off_struct, off_strings=off_strings, size_struct=size_struct)

def images(tree):
    out = []
    conf = tree['root'].find('images')
    if conf is None: return out
    for i, img in enumerate(conf.children):
        d = dict(idx=i, node=img, name=img.name, desc=img.props.get('description', b'').rstrip(b'\0').decode('latin1'),
                 type=img.props.get('type', b'').rstrip(b'\0').decode('latin1'),
                 arch=img.props.get('arch', b'').rstrip(b'\0').decode('latin1'),
                 os=img.props.get('os', b'').rstrip(b'\0').decode('latin1'),
                 comp=img.props.get('compression', b'').rstrip(b'\0').decode('latin1'))
        if 'data' in img.props:
            off = None
            for (node, pn, val, so) in tree['props']:
                if node is img and pn == 'data':
                    off = so + 12
            d['data_off'] = off; d['data_size'] = len(img.props['data'])
        out.append(d)
    return out

def digest(algo, data):
    if algo == 'crc32': return zlib.crc32(data) & 0xffffffff
    if algo == 'sha1': return int.from_bytes(hashlib.sha1(data).digest(), 'big')
    if algo == 'sha256': return int.from_bytes(hashlib.sha256(data).digest(), 'big')
    return None

def cmd_info(path):
    b = open(path, 'rb').read()
    t = parse(b)
    print('FIT: totalsize=%d version=17 struct@%d strings@%d' % (t['totalsize'], t['off_struct'], t['off_strings']))
    r = t['root']
    for k in ('description', 'creator', 'platform'):
        if k in r.props: print('  /:%s = %s' % (k, r.props[k].rstrip(b'\0').decode('latin1')))
    if 'timestamp' in r.props:
        import datetime
        ts = int.from_bytes(r.props['timestamp'], 'big')
        print('  /:timestamp = %d (%s UTC)' % (ts, datetime.datetime.utcfromtimestamp(ts)))
    cfg = r.find('configurations')
    imgs = images(t)
    algos = {}
    nsig = 0
    for im in imgs:
        line = '  [%2d] %-34s type=%-8s size=%-9s off=%-9s algo=' % (im['idx'], '(' + im['name'] + ')', im['type'] + ',', im.get('data_size'), im.get('data_off'))
        parts = []
        for h in im['node'].children:
            algo = h.props.get('algo', b'').rstrip(b'\0').decode('latin1')
            algos[algo] = algos.get(algo, 0) + 1
            if 'signature' in algo or algo.startswith('rsa'): nsig += 1
            rec = '?'
            if algo in ('crc32', 'sha1', 'sha256') and 'data' in im['node'].props:
                v = digest(algo, im['node'].props['data'])
                stored = int.from_bytes(h.props['value'], 'big')
                rec = 'stored=%s recomputed=%s %s' % (format(stored, 'x' if algo == 'crc32' else 'd'), format(v, 'x' if algo == 'd' and algo != 'crc32' else 'x'), 'OK' if v == stored else 'MISMATCH')
            parts.append('%s(%s)' % (h.name, rec))
        print(line + ','.join(parts))
    print('  hash algorithms used: %s ; signature nodes: %d' % (algos, nsig))
    if cfg:
        for c in cfg.children:
            print('  configuration %s: %s' % (c.name, {k: v.rstrip(b'\0').decode('latin1') for k, v in c.props.items()}))

def cmd_forge(path, out, patches, replaces=(), desc=None, restamp=True):
    b = bytearray(open(path, 'rb').read())
    t = parse(bytes(b))
    imgs = images(t)
    by_name = {im['name']: im for im in imgs}
    modified = set()
    for p in patches:
        name, off, hexs = p.split(':', 2)
        im = by_name[name]
        new = bytes.fromhex(hexs.replace(' ', ''))
        old = bytes(b[im['data_off'] + int(off):im['data_off'] + int(off) + len(new)])
        b[im['data_off'] + int(off):im['data_off'] + int(off) + len(new)] = new
        modified.add(name)
        print('patched image %s data@%d+0x%x: %s -> %s' % (name, im['data_off'], int(off), old.hex(), new.hex()))
    for r in replaces:
        name, fn = r.split(':', 1)
        im = by_name[name]
        new = open(fn, 'rb').read()
        if len(new) != im['data_size']:
            sys.exit('replacement for %s is %d bytes, image data is %d bytes' % (name, len(new), im['data_size']))
        old = bytes(b[im['data_off']:im['data_off'] + im['data_size']])
        b[im['data_off']:im['data_off'] + im['data_size']] = new
        modified.add(name)
        print('replaced image %s data@%d (%d bytes): %d bytes differ' % (name, im['data_off'], len(new), sum(1 for x, y in zip(old, new) if x != y)))
    for im in ([] if not restamp else imgs):
        if im['name'] not in modified: continue
        data = bytes(b[im['data_off']:im['data_off'] + im['data_size']])
        for h in im['node'].children:
            algo = h.props.get('algo', b'').rstrip(b'\0').decode('latin1')
            if algo in ('crc32', 'sha1', 'sha256'):
                # locate the 'value' property data of this hash node in the struct block
                for (node, pn, val, so) in t['props']:
                    if node is h and pn == 'value':
                        dpos = so + 12
                        old = int.from_bytes(bytes(b[dpos:dpos+len(val)]), 'big')
                        new = digest(algo, data)
                        if len(val) == 4: newb = struct.pack('>I', new)
                        else: newb = new.to_bytes(len(val), 'big')
                        b[dpos:dpos+len(val)] = newb
                        print('re-stamped %s/%s algo=%s stored=%s -> %s' % (im['name'], h.name, algo, format(old, 'x'), format(new, 'x')))
    open(out, 'wb').write(b)
    t2 = parse(bytes(b))
    print('wrote %s (%d bytes, same size as original: %s)' % (out, len(b), len(b) == t['totalsize']))

if __name__ == '__main__':
    if sys.argv[1] == 'info':
        cmd_info(sys.argv[2])
    elif sys.argv[1] == 'forge':
        args = sys.argv[2:]
        patches = []; replaces = []; desc = None; restamp = True
        rest = []
        i = 0
        while i < len(args):
            if args[i] == '--patch': patches.append(args[i+1]); i += 2
            elif args[i] == '--replace': replaces.append(args[i+1]); i += 2
            elif args[i] == '--no-restamp': restamp = False; i += 1
            elif args[i] == '--desc': desc = args[i+1]; i += 2
            else: rest.append(args[i]); i += 1
        cmd_forge(rest[0], rest[1], patches, replaces, desc, restamp)
