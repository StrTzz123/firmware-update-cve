#!/usr/bin/env python3
"""UBI image surgery (Python stdlib only).

usage:
  ubi.py layout <ubi>                              -> PEB -> volume/lnum map, header CRC status
  ubi.py transplant <ubi> <out> <volname> <newfile>
        Replace only the data bytes of volume <volname> with <newfile>. Every EC/VID header
        byte of the shipped image is left untouched, so the result is exactly as "valid"
        for UBI as the vendor image (UBI stores no per-LEB CRC for this volume).
"""
import struct, sys, zlib

PEB = 131072

def ucrc(x):
    # Qualcomm UBI crc: zlib crc32 without the final inversion
    # (confirmed: firmware usr/sbin/ubicrc32 "123456789" -> 0x340bc6d9)
    return (zlib.crc32(x) & 0xffffffff) ^ 0xffffffff

def rd(b, off, fmt):
    return struct.unpack_from(fmt, b, off)

def parse(b):
    pebs = []
    for n in range(len(b) // PEB):
        p = b[n * PEB:(n + 1) * PEB]
        if p[:4] != b'UBI#':
            pebs.append(None); continue
        e = dict(peb=n, ec=rd(p, 8, '>Q')[0], vid_off=rd(p, 16, '>I')[0], data_off=rd(p, 20, '>I')[0],
                 seq=rd(p, 24, '>I')[0])
        e['crc_ok'] = (ucrc(p[:60]) == rd(p, 60, '>I')[0])
        v = p[e['vid_off']:e['vid_off'] + 64]
        if v[:4] == b'UBI!':
            e.update(vol_type=v[5], copy=v[6], compat=v[7], vol_id=rd(v, 8, '>I')[0], lnum=rd(v, 12, '>I')[0],
                     data_size=rd(v, 16, '>I')[0], used_ebs=rd(v, 20, '>I')[0], data_pad=rd(v, 24, '>I')[0],
                     data_crc=rd(v, 28, '>I')[0], sqnum=rd(v, 36, '>Q')[0])
            e['vid_crc_ok'] = (ucrc(v[:60]) == rd(v, 60, '>I')[0])
        pebs.append(e)
    return pebs

def vtbl(b, pebs):
    names = {}
    for e in pebs:
        if e and e.get('vol_id', 0) >= 0x7FF00000 and e.get('lnum') == 0:   # layout volume id 0x7FFFEFFF
            data = b[e['peb'] * PEB + e['data_off']:][:PEB - e['data_off']]
            for i in range(128):
                r = data[i * 172:(i + 1) * 172]
                if not any(r[:168]): break
                if ucrc(r[:168]) != rd(r, 168, '>I')[0]: continue
                # this (Qualcomm-built) table keeps name_len at 14, vol_type at 12, name at 16,
                # CRC over 168 bytes stored at 168 (matches ubireader's reported record CRCs)
                nl = rd(r, 14, '>H')[0]
                names[i] = dict(reserved=rd(r, 0, '>I')[0], vol_type=r[12], name=r[16:16 + nl].decode('latin1'))
    return names

def cmd_layout(path):
    b = open(path, 'rb').read()
    pebs = parse(b)
    names = vtbl(b, pebs)
    print('PEB  EC  vol_id vol_name      type lnum data_size used_ebs data_pad data_crc sqnum ec_crc vid_crc')
    for e in pebs:
        if e is None:
            print('%4d  (no EC header)' % pebs.index(e)); continue
        if 'vol_id' not in e:
            print('%4d %3d  (EC only)' % (e['peb'], e['ec'])); continue
        nm = names.get(e['vol_id'], {}).get('name', 'layout' if e['vol_id'] >= 0x7FF00000 else '?')
        print('%4d %3d  %6d %-13s  %d  %4d %9d %8d %8d %8d %6d   %s   %s' % (
            e['peb'], e['ec'], e['vol_id'], nm, e['vol_type'], e['lnum'], e['data_size'], e['used_ebs'],
            e['data_pad'], e['data_crc'], e['sqnum'], e['crc_ok'], e['vid_crc_ok']))
    for i, v in sorted(names.items()):
        print('vol %d: %s' % (i, v))

def cmd_transplant(path, out, volname, newfile):
    b = bytearray(open(path, 'rb').read())
    pebs = parse(bytes(b))
    names = vtbl(bytes(b), pebs)
    vid = None
    for i, v in names.items():
        if v['name'] == volname: vid = i
    if vid is None: sys.exit('volume %s not found' % volname)
    new = open(newfile, 'rb').read()
    mine = sorted([e for e in pebs if e and e.get('vol_id') == vid], key=lambda e: e['lnum'])
    do = mine[0]['data_off']; leb = PEB - do
    nleb = (len(new) + leb - 1) // leb
    print('volume %s (id %d): %d PEBs (%d..%d), LEB=%d, data_offset=%d, all header CRCs ok: %s' % (
        volname, vid, len(mine), mine[0]['peb'], mine[-1]['peb'], leb, do,
        all(e['crc_ok'] and e['vid_crc_ok'] for e in mine)))
    print('new content: %d bytes = %d LEBs (capacity %d LEBs = %d bytes)' % (len(new), nleb, len(mine), len(mine) * leb))
    if nleb > len(mine): sys.exit('new content does not fit')
    for i, e in enumerate(mine):
        chunk = new[i * leb:(i + 1) * leb]
        chunk = chunk + b'\xff' * (leb - len(chunk))
        o = e['peb'] * PEB + do
        b[o:o + leb] = chunk
    open(out, 'wb').write(b)
    print('written %s (%d bytes); header map identical: %s' % (out, len(b), parse(bytes(b)) == pebs))

if __name__ == '__main__':
    if sys.argv[1] == 'layout': cmd_layout(sys.argv[2])
    elif sys.argv[1] == 'transplant': cmd_transplant(*sys.argv[2:])
