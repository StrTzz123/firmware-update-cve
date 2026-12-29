#!/usr/bin/env python3
"""FIT (uImage FDT) + UBI container tool for the TRENDnet TEW-929DRU vendor firmware (B10-30).

The vendor update file is:  18-byte ASCII header "UR_C" + 6-char board id + 8 hex CRC digits,
followed by a Flattened Image Tree (FDT/FIT, magic d00dfeed) whose `ubi` node holds a full UBI
image (320 x 128 KiB PEBs) that in turn holds the SquashFS rootfs.

sub-commands
  inspect <vendor.bin>              print header, CRC check and the FIT image-node table
  extract <vendor.bin> <outdir>     write header-less FIT, every FIT image node and every UBI volume
  repack <vendor.bin> <ubi.img> <out.bin> [--board-id BID]
                                    replace the `ubi` node payload (must be same length), refresh the
                                    crc32 hash values of the FIT nodes and rebuild the 18-byte header
"""
import argparse
import struct
import sys
import zlib
from pathlib import Path

FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9
HDR_LEN = 18
_TBL = None


def _table():
    global _TBL
    if _TBL is None:
        t = []
        for i in range(256):
            c = i << 24
            for _ in range(8):
                c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
            t.append(c)
        _TBL = t
    return _TBL


def crc32_mpeg2(buf):
    """CRC-32/MPEG-2: poly 0x04C11DB7, MSB-first, init 0xFFFFFFFF, no final XOR (um_handle_header's CRC)."""
    tbl = _table()
    crc = 0xFFFFFFFF
    for b in buf:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ tbl[((crc >> 24) & 0xFF) ^ b]
    return crc


def parse_fdt(fdt):
    """Return (header dict, nodes).  A node is {path, props{name: raw}, prop_off{name: file offset}}."""
    magic, totalsize, off_struct, off_strings, off_rsv, version, last_comp, cpuid, size_strings, size_struct = \
        struct.unpack_from('>10I', fdt, 0)
    assert magic == 0xD00DFEED, 'not an FDT'
    hdr = dict(totalsize=totalsize, off_dt_struct=off_struct, off_dt_strings=off_strings,
               off_mem_rsvmap=off_rsv, version=version, size_dt_strings=size_strings, size_dt_struct=size_struct)
    pos, end, stack, nodes, cur = off_struct, off_struct + size_struct, [], [], None
    while pos < end:
        tok, = struct.unpack_from('>I', fdt, pos)
        pos += 4
        if tok == FDT_BEGIN_NODE:
            e = fdt.index(b'\0', pos)
            stack.append(fdt[pos:e].decode())
            pos = (e + 1 + 3) & ~3
            cur = {'path': '/' + '/'.join(s for s in stack if s), 'props': {}, 'prop_off': {}}
            nodes.append(cur)
        elif tok == FDT_END_NODE:
            stack.pop()
        elif tok == FDT_PROP:
            ln, nameoff = struct.unpack_from('>II', fdt, pos)
            pos += 8
            ns = off_strings + nameoff
            pn = fdt[ns:fdt.index(b'\0', ns)].decode()
            cur['props'][pn] = fdt[pos:pos + ln]
            cur['prop_off'][pn] = pos
            pos = (pos + ln + 3) & ~3
        elif tok == FDT_NOP:
            continue
        elif tok == FDT_END:
            break
        else:
            raise ValueError('bad token %#x at %#x' % (tok, pos - 4))
    return hdr, nodes


def fit_images(fit):
    hdr, nodes = parse_fdt(fit)
    imgs = [n for n in nodes if n['path'].startswith('/images/') and n['path'].count('/') == 2 and 'data' in n['props']]
    hashes = [n for n in nodes if '/hash' in n['path']]
    sigs = [n for n in nodes if 'signature' in n['path']]
    return hdr, imgs, hashes, sigs


def ubi_crc(buf):
    """Linux crc32(UBI_CRC32_INIT, ...) = reflected CRC-32 without the final XOR (CRC-32/JAMCRC)."""
    return zlib.crc32(buf) ^ 0xFFFFFFFF


def ubi_fix_hdrs(peb_bytes, vid_off=2048):
    """Recompute the CRC of the EC header (first 60 bytes -> @60) and VID header (first 60 -> @+60) of one PEB."""
    b = bytearray(peb_bytes)
    b[60:64] = struct.pack('>I', ubi_crc(bytes(b[:60])))
    v = vid_off
    if b[v:v + 4] == b'UBI!':
        b[v + 60:v + 64] = struct.pack('>I', ubi_crc(bytes(b[v:v + 60])))
    return bytes(b)


def ubi_volumes(ubi):
    """Parse a UBI image (128 KiB PEBs, VID header at 2048, data at 4096; CRC-32 checked on EC/VID headers and
    on the volume-table records).

    Returns ({vol_id: name}, {vol_id: {lnum: data bytes}}, {vol_id: (vol_type, reserved_pebs)}, [(peb, vol_id, lnum)]).
    Field offsets follow <mtd/ubi-media.h>: VID hdr vol_type@5 vol_id@8 lnum@12 data_size@20 crc@60;
    vtbl record reserved_pebs@0 data_pad@8 vol_type@12 upd_marker@13 name_len@14 name@16 crc@168.
    """
    assert ubi[:4] == b'UBI#'
    peb, vid_off, data_off = 0x20000, 2048, 4096
    names, vols, meta, layout, bad = {}, {}, {}, [], 0
    for i in range(len(ubi) // peb):
        b = ubi[i * peb:(i + 1) * peb]
        if b[:4] != b'UBI#':
            continue
        ec_vid, ec_data = struct.unpack_from('>II', b, 16)
        assert (ec_vid, ec_data) == (vid_off, data_off), (i, ec_vid, ec_data)
        assert struct.unpack_from('>I', b, 60)[0] == ubi_crc(b[:60]), 'bad EC header CRC at PEB %d' % i
        v = b[vid_off:vid_off + 64]
        if v[:4] != b'UBI!':
            continue
        assert struct.unpack_from('>I', v, 60)[0] == ubi_crc(v[:60]), 'bad VID header CRC at PEB %d' % i
        vol_id, lnum, data_size = struct.unpack_from('>III', v, 8)
        vol_type = v[5]
        if vol_id == 0x7FFFEFFF:                          # layout volume: 128 x 172-byte volume-table records
            for idx, rec in enumerate(range(data_off, data_off + 128 * 172, 172)):
                r = b[rec:rec + 172]
                if r[:4] == b'\x00\x00\x00\x00' or r == b'\xff' * 172:
                    continue                             # empty / erased slot
                if struct.unpack_from('>I', r, 168)[0] != ubi_crc(r[:168]):
                    raise ValueError('bad volume-table record CRC at slot %d' % idx)
                names[idx] = r[16:16 + struct.unpack_from('>H', r, 14)[0]].decode()
                meta[idx] = (r[12], struct.unpack_from('>I', r, 0)[0], r[13])
            continue
        d = vols.setdefault(vol_id, {})
        assert lnum not in d
        d[lnum] = b[data_off:data_off + data_size] if (vol_type == 2 and data_size) else b[data_off:data_off + peb - data_off]
        layout.append((i, vol_id, lnum))
    return names, vols, meta, layout


def cmd_inspect(path):
    src = Path(path).read_bytes()
    hdr = src[:HDR_LEN]
    print('file: %s  size=%d' % (path, len(src)))
    print('header[0:18] = %r  magic=%r board_id=%r crc=%r' % (hdr, hdr[:4], hdr[4:10], hdr[10:18]))
    want = '%08x' % crc32_mpeg2(src[HDR_LEN:])
    print('CRC-32/MPEG-2(payload[18:]) = %s  -> %s' % (want, 'MATCH' if want == hdr[10:18].decode() else 'MISMATCH'))
    fit = src[HDR_LEN:]
    fh, imgs, hashes, sigs = fit_images(fit)
    print('FIT magic=%08x totalsize=%d  payload len=%d  hash nodes=%d  signature nodes=%d' %
          (struct.unpack_from('>I', fit)[0], fh['totalsize'], len(fit), len(hashes), len(sigs)))
    for n in imgs:
        p = n['props']
        d = p['data']
        desc = p.get('description', b'').rstrip(b'\0').decode(errors='replace')
        print('%-22s data@%#-10x size=%-9d type=%-9s %s' % (n['path'].split('/')[-1].split('-')[0], n['prop_off']['data'], len(d),
                                                     p.get('type', b'?').decode(), desc))
        for hn in hashes:
            if hn['path'].startswith(n['path'] + '/'):
                val, = struct.unpack('>I', hn['props']['value'])
                print('    %-18s algo=%-6s value=%08x  stored==crc32(data): %s' % (
                    hn['path'].split('/')[-1], hn['props'].get('algo', b'?').decode(), val, val == (zlib.crc32(d) & 0xFFFFFFFF)))
    algos = sorted({hn['props'].get('algo', b'?').decode() for hn in hashes})
    print('hash algorithms used: %s' % algos)


def cmd_extract(path, out):
    out = Path(out)
    (out / 'fit_images').mkdir(parents=True, exist_ok=True)
    src = Path(path).read_bytes()
    fit = src[HDR_LEN:]
    (out / 'image.fit').write_bytes(fit)
    _, imgs, _, _ = fit_images(fit)
    for n in imgs:                                     # files are named <node>-<sha1>; keep the readable prefix
        (out / 'fit_images' / n['path'].split('/')[-1].split('-')[0]).write_bytes(n['props']['data'])
    ubi = (out / 'fit_images' / 'ubi').read_bytes()
    names, vols, meta, layout = ubi_volumes(ubi)
    print('UBI volumes (id: name): %s' % names)
    (out / 'ubi').mkdir(exist_ok=True)
    for vid, lebs in sorted(vols.items()):
        full = b''.join(lebs[i] for i in range(len(lebs)))
        (out / 'ubi' / ('%s.img' % names.get(vid, vid))).write_bytes(full)
        print('  vol %d %-12s LEBs=%-4d bytes=%-9d %s reserved_pebs=%d' % (
            vid, names.get(vid), len(lebs), len(full), 'static' if meta[vid][0] == 2 else 'dynamic', meta[vid][1]))


def cmd_repack(path, ubi_img, outp, board_id=None):
    src = bytearray(Path(path).read_bytes())
    new_ubi = Path(ubi_img).read_bytes()
    _, imgs, _, _ = fit_images(bytes(src[HDR_LEN:]))
    n = [i for i in imgs if i['path'].split('/')[-1].startswith('ubi-')][0]
    off, size = n['prop_off']['data'], len(n['props']['data'])
    assert len(new_ubi) == size, 'replacement ubi payload must keep %d bytes (got %d)' % (size, len(new_ubi))
    src[HDR_LEN + off:HDR_LEN + off + size] = new_ubi
    _, imgs, hashes, _ = fit_images(bytes(src[HDR_LEN:]))
    for n in imgs:                                   # refresh crc32 hash@1 values (4-byte BE cell) in place
        data = bytes(src[HDR_LEN + n['prop_off']['data']:HDR_LEN + n['prop_off']['data'] + len(n['props']['data'])])
        for hn in hashes:
            if hn['path'].startswith(n['path'] + '/'):
                val = zlib.crc32(data) & 0xFFFFFFFF
                po = HDR_LEN + hn['prop_off']['value']
                src[po:po + 4] = struct.pack('>I', val)
                print('refreshed %s/%s value=%08x' % (n['path'].split('/')[-1].split('-')[0], hn['path'].split('/')[-1], val))
    if board_id:
        src[4:10] = board_id.encode()
    src[10:18] = ('%08x' % crc32_mpeg2(bytes(src[HDR_LEN:]))).encode()
    Path(outp).write_bytes(bytes(src))
    print('wrote %s (%d bytes) header=%r' % (outp, len(src), bytes(src[:HDR_LEN])))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('inspect'); a.add_argument('bin')
    a = sp.add_parser('extract'); a.add_argument('bin'); a.add_argument('out')
    a = sp.add_parser('repack'); a.add_argument('bin'); a.add_argument('ubi'); a.add_argument('out'); a.add_argument('--board-id')
    args = ap.parse_args()
    {'inspect': lambda: cmd_inspect(args.bin), 'extract': lambda: cmd_extract(args.bin, args.out),
     'repack': lambda: cmd_repack(args.bin, args.ubi, args.out, args.board_id)}[args.cmd]()


if __name__ == '__main__':
    sys.exit(main())
