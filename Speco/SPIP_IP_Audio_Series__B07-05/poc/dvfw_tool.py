#!/usr/bin/env python3
"""Tool for the Speco "DVFW" firmware container + its JFFS2 payload (stdlib only).

Container layout (all multi-byte header fields are BIG-endian):
  0x00  4   mark      "DVFW"
  0x04  4   magic     55 aa 56 ab
  0x08  4   node_count (1)
  0x0C  48  node[0]:
        +0x00 u32 flags        (1)
        +0x04 u32 payload offset (0x3C)
        +0x08 u32 target address / partition size (0x800000)
        +0x0C u32 payload length
        +0x10 16s partition name ("app")
        +0x20 16s MD5 (raw digest) of payload[0:payload_len]   <-- the ONLY integrity value
  0x3C  ..  JFFS2 payload

usage:
  dvfw_tool.py inspect <app.bin>                 print header, verify MD5, list JFFS2 erase geometry
  dvfw_tool.py nodes  <app.bin> <path-in-image>   list JFFS2 nodes of a file (e.g. bin/upgrade.sh)
  dvfw_tool.py forge  <app.bin> <out.bin> --file <path-in-image> --hex <hexbytes> [--at N] [--no-restamp]
  dvfw_tool.py extract <app.bin> <out.jffs2>      dump payload only
"""
import sys, struct, zlib, hashlib, pathlib

def crc32_jffs2(b):
    """Linux crc32(0, b) == raw reflected CRC-32, no init/final xor."""
    return zlib.crc32(b, 0xffffffff) ^ 0xffffffff

def parse_header(img):
    assert img[:4] == b'DVFW', 'bad mark'
    mark, magic, count = img[:4], img[4:8], struct.unpack('>I', img[8:12])[0]
    flags, off, addr, size = struct.unpack('>IIII', img[12:28])
    name = img[28:44].rstrip(b'\0')
    md5 = img[44:60]
    return dict(mark=mark, magic=magic, count=count, flags=flags, off=off, addr=addr,
                size=size, name=name, md5=md5)

def restamp(img):
    h = parse_header(img)
    digest = hashlib.md5(img[h['off']:h['off'] + h['size']]).digest()
    out = bytearray(img)
    out[44:60] = digest
    return bytes(out)

# ---------------- JFFS2 ----------------
def scan(j):
    """Linear scan. Returns (nodes, sector_size). Each node: dict(off,totlen,type,...)."""
    nodes, off, sector, gaps = [], 0, None, []
    n = len(j)
    while off + 4 <= n:
        if j[off:off + 2] != b'\x85\x19':
            # padding until next node
            nxt = j.find(b'\x85\x19', off + 2)
            if nxt < 0:
                break
            if all(c in (0xff, 0x00) for c in j[off:nxt]):
                gaps.append((off, nxt))
            off = nxt
            continue
        magic, ntype, totlen = struct.unpack('<HHI', j[off:off + 8])
        if totlen < 12 or off + totlen > n:
            off += 4
            continue
        node = dict(off=off, totlen=totlen, type=ntype)
        if ntype == 0xe002:  # inode
            (_magic_ntype, totlen2, hdr_crc, ino, ver, mode, uid, gid, isize, atime, mtime,
             ctime, doff, csize, dsize, compr, usercompr, flags, data_crc, node_crc) = struct.unpack('<IIIIIIHHIIIIIIIBBHII', j[off:off + 68])
            node.update(ino=ino, ver=ver, mode=mode, isize=isize, doff=doff, csize=csize,
                        dsize=dsize, compr=compr, data_crc=data_crc, node_crc=node_crc,
                        hdr_crc=hdr_crc)
        elif ntype == 0xe001:  # dirent
            pino, version, ino, mctime, nsize, mtype = struct.unpack('<IIIIBB', j[off + 12:off + 30])
            node.update(pino=pino, ino=ino, name=j[off + 40:off + 40 + nsize].decode('latin1'), nsize=nsize)
        elif ntype == 0xe004 or ntype == 0xe008 or ntype == 0xe009:
            pass
        nodes.append(node)
        off += (totlen + 3) & ~3
    if gaps:
        cand = [4096, 8192, 16384, 32768, 65536, 131072, 262144]
        for s in cand:
            if all(e % s == 0 for _, e in gaps):
                sector = s
    return nodes, sector

def file_nodes(j, path):
    nodes, sector = scan(j)
    ino = None
    cur = 1  # root inode
    parts = path.strip('/').split('/')
    for i, part in enumerate(parts):
        hit = [d for d in nodes if d['type'] == 0xe001 and d['pino'] == cur and d['name'] == part]
        if not hit:
            raise SystemExit('not found: %s (at %s)' % (path, part))
        d = max(hit, key=lambda x: x['ino'])
        cur = d['ino']
    return [x for x in nodes if x['type'] == 0xe002 and x['ino'] == cur], nodes

def read_file(j, fnodes):
    out = {}
    for nd in fnodes:
        data = j[nd['off'] + 68: nd['off'] + 68 + nd['csize']]
        # on-disk values (Linux mtd): 0x00 NONE, 0x01 ZERO, 0x02 RTIME, 0x06 ZLIB, 0x07 LZO
        if nd['compr'] == 0x00:
            raw = data[:nd['dsize']]
        elif nd['compr'] == 0x06:
            raw = zlib.decompressobj().decompress(data)
        elif nd['compr'] == 0x01:
            raw = b'\0' * nd['dsize']
        else:
            raise SystemExit('unsupported compression 0x%02x' % nd['compr'])
        out[nd['doff']] = raw
    buf = b''
    for k in sorted(out):
        buf = buf.ljust(k, b'\0') + out[k]
    return buf[:max(out) + len(out[max(out)])] if out else b''

def main():
    a = sys.argv[1:]
    cmd = a[0]
    img = pathlib.Path(a[1]).read_bytes()
    if cmd == 'inspect':
        h = parse_header(img)
        for k, v in h.items():
            print('%-7s %s' % (k, v.hex() if isinstance(v, bytes) else v))
        payload = img[h['off']:h['off'] + h['size']]
        calc = hashlib.md5(payload).digest()
        print('payload md5 computed : %s' % calc.hex())
        print('header md5 field     : %s' % h['md5'].hex())
        print('MD5 matches          : %s' % (calc == h['md5']))
        print('sha256(payload)      : %s' % hashlib.sha256(payload).hexdigest())
        nodes, sector = scan(payload)
        from collections import Counter
        print('jffs2 nodes          : %s  sector_size=0x%x' % (dict(Counter(hex(n['type']) for n in nodes)), sector or 0))
        print('compr types          : %s' % dict(Counter(hex(n['compr']) for n in nodes if n['type'] == 0xe002)))
        inodes = [n for n in nodes if n['type'] == 0xe002]
        all_ok = sum(
            1 for nd in inodes
            if crc32_jffs2(payload[nd['off']:nd['off'] + 8]) == nd['hdr_crc']
            and crc32_jffs2(payload[nd['off']:nd['off'] + 60]) == nd['node_crc']
            and crc32_jffs2(payload[nd['off'] + 68:nd['off'] + 68 + nd['csize']]) == nd['data_crc']
        )
        print('inode CRCs valid     : %d/%d (hdr_crc + node_crc@+64 + data_crc@+60)' % (all_ok, len(inodes)))
        for nd in inodes[:3]:
            hdr = payload[nd['off']:nd['off'] + 8]
            print('  node@0x%06x hdr_crc ok=%s compr=0x%02x csize=%d dsize=%d' % (
                nd['off'], crc32_jffs2(hdr) == nd['hdr_crc'], nd['compr'], nd['csize'], nd['dsize']))
        return
    if cmd == 'nodes':
        fn, _ = file_nodes(img[parse_header(img)['off']:], a[2])
        base = parse_header(img)['off']
        j = img[base:]
        for nd in fn:
            print('node @0x%06x (file 0x%06x) ino=%d ver=%d doff=%d csize=%d dsize=%d compr=0x%02x node_crc=%08x data_crc=%08x' % (
                nd['off'], nd['off'] + base, nd['ino'], nd['ver'], nd['doff'], nd['csize'], nd['dsize'], nd['compr'], nd['node_crc'], nd['data_crc']))
        print('content: %r' % read_file(j, fn))
        return
    if cmd == 'extract':
        h = parse_header(img)
        pathlib.Path(a[2]).write_bytes(img[h['off']:h['off'] + h['size']])
        return
    if cmd == 'forge':
        out = a[2]
        args = a[3:]
        opt = {args[i]: args[i + 1] for i in range(0, len(args) - 1, 2) if args[i].startswith('--')}
        restamp_md5 = '--no-restamp' not in args
        target = bytes.fromhex(opt['--hex'])
        h = parse_header(img)
        buf = bytearray(img)
        j0 = h['off']
        fn, _ = file_nodes(bytes(buf[j0:]), opt['--file'])
        at = int(opt.get('--at', '0'))
        # walk nodes to find the one covering byte offset `at`
        cur, rem, pos = at, target, None
        while rem:
            nd = [n for n in fn if n['doff'] <= cur < n['doff'] + n['dsize']]
            if not nd:
                raise SystemExit('offset %d not covered' % cur)
            nd = max(nd, key=lambda x: (x['doff'] == cur, x['ver']))
            raw = bytearray(read_file(bytes(buf[j0:]), [nd]))
            take = min(len(rem), len(raw) - (cur - nd['doff']))
            raw[cur - nd['doff']:cur - nd['doff'] + take] = rem[:take]
            if len(raw) != nd['dsize']:
                raise SystemExit('length change not supported')
            if nd['compr'] == 0x00:
                if len(raw) != nd['csize']:
                    raise SystemExit('COMPR_NONE node: length must stay %d' % nd['csize'])
                data = bytes(raw)
            elif nd['compr'] == 0x06:
                data = zlib.compress(bytes(raw), 9)
                if len(data) > nd['csize']:
                    raise SystemExit('recompressed data (%d) larger than csize (%d)' % (len(data), nd['csize']))
                data = data.ljust(nd['csize'], b'\0')
            else:
                raise SystemExit('forge: unsupported compression 0x%02x' % nd['compr'])
            o = j0 + nd['off']
            buf[o + 68:o + 68 + nd['csize']] = data
            struct.pack_into('<I', buf, o + 60, crc32_jffs2(data))                 # data_crc @ +60
            struct.pack_into('<I', buf, o + 64, crc32_jffs2(bytes(buf[o:o + 60]))) # node_crc @ +64 (covers header[0:60])
            print('patched node @0x%06x (file 0x%06x) compr=0x%02x csize=%d doff=%d : %d bytes' % (
                nd['off'], o, nd['compr'], nd['csize'], nd['doff'], take))
            rem = rem[take:]
            cur += take
        if restamp_md5:
            print('restamped MD5 at 0x2c: %s -> %s' % (bytes(buf[44:60]).hex(), hashlib.md5(bytes(buf[j0:j0 + h['size']])).digest().hex()))
            buf[44:60] = hashlib.md5(bytes(buf[j0:j0 + h['size']])).digest()
        else:
            print('MD5 field left UNCHANGED (%s) -- negative control' % bytes(buf[44:60]).hex())
        pathlib.Path(out).write_bytes(bytes(buf))
        return
    raise SystemExit(__doc__)

if __name__ == '__main__':
    main()
