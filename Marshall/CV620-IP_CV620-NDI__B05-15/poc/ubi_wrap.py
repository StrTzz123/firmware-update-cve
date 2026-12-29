#!/usr/bin/env python3
"""ubi_wrap.py - read / replace the SquashFS payload inside the UBI image that forms the
"filesystem" section of the Marshall/Lumens CV620 master firmware.

UBI geometry on the DM8127 NAND: PEB 0x20000, min I/O 0x800, VID header at 0x800,
data at 0x1000 (=> 0x1F000 payload bytes per LEB). All multi-byte header fields are
big-endian. The vendor volume is a *dynamic* UBI volume (vol_type 1, data_size 0,
data_crc 0), so no per-LEB data CRC exists: replacing the payload needs no header
change at all. EC headers, volume table and VID headers are verified (CRC32) and
then kept byte for byte as the vendor shipped them.

usage: ubi_wrap.py info    <ubi.bin>
       ubi_wrap.py extract <ubi.bin> <out.squashfs>
       ubi_wrap.py replace <ubi.bin> <new.squashfs> <out.ubi>
"""
import struct, sys, zlib

PEB = 0x20000
LEB = 0x1F000
EC_MAGIC = b'UBI#'
VID_MAGIC = b'UBI!'


def ubi_crc(data):
    return zlib.crc32(data) ^ 0xFFFFFFFF


def parse(img):
    assert img[0:4] == EC_MAGIC, 'not a UBI image'
    vid_off, data_off = struct.unpack_from('>II', img, 16)
    assert (vid_off, data_off) == (0x800, 0x1000), (vid_off, data_off)
    lebs = []
    for pnum in range(len(img) // PEB):
        p = img[pnum * PEB:(pnum + 1) * PEB]
        if p[0:4] != EC_MAGIC:
            continue
        ec_crc, = struct.unpack_from('>I', p, 60)
        assert ubi_crc(p[:60]) == ec_crc, 'EC header CRC mismatch at PEB %d' % pnum
        v = p[vid_off:vid_off + 64]
        if v[0:4] != VID_MAGIC:
            continue
        vid_crc, = struct.unpack_from('>I', v, 60)
        assert ubi_crc(v[:60]) == vid_crc, 'VID header CRC mismatch at PEB %d' % pnum
        vol_type = v[5]
        vol_id, lnum, _pad, data_size, used_ebs, data_pad, data_crc = struct.unpack_from('>IIIIIII', v, 8)
        lebs.append(dict(pnum=pnum, vol_id=vol_id, lnum=lnum, vol_type=vol_type,
                         data_size=data_size, used_ebs=used_ebs, data_pad=data_pad,
                         data_crc=data_crc))
    return lebs


def volume_lebs(lebs):
    """data LEBs of the file-system volume (the largest ordinary volume)."""
    vols = {}
    for l in lebs:
        if l['vol_id'] < 0x7FFFE0:          # skip layout (0x7FFFE0) and internal volumes
            vols.setdefault(l['vol_id'], []).append(l)
    vid = max(vols, key=lambda k: len(vols[k]))
    return vid, sorted(vols[vid], key=lambda l: l['lnum'])


def describe(img):
    vid, ls = volume_lebs(parse(img))
    f = ls[0]
    kind = {1: 'dynamic', 2: 'static'}.get(f['vol_type'], str(f['vol_type']))
    print('[*] UBI volume id %d: %d LEBs, type %s, used_ebs=%d, data_pad=%d, data_crc=%d' % (
        vid, len(ls), kind, f['used_ebs'], f['data_pad'], f['data_crc']))
    return vid, ls


def extract_bytes(img):
    vid, ls = describe(img)
    out = bytearray()
    for l in ls:
        out += img[l['pnum'] * PEB + 0x1000:(l['pnum'] + 1) * PEB]
    print('[*] extracted payload: %d bytes, magic %r' % (len(out), bytes(out[:4])))
    return bytes(out)


def replace_bytes(img, new):
    img = bytearray(img)
    vid, ls = describe(bytes(img))
    cap = len(ls) * LEB
    print('[*] new SquashFS: %d bytes (capacity of the same %d LEBs: %d)' % (len(new), len(ls), cap))
    assert len(new) <= cap, 'new payload does not fit into the existing volume layout'
    new = new + b'\xff' * (cap - len(new))
    for l in ls:
        chunk = new[l['lnum'] * LEB:(l['lnum'] + 1) * LEB]
        base = l['pnum'] * PEB
        img[base + 0x1000:base + PEB] = chunk
        if l['vol_type'] == 2:   # static volume: refresh data_crc + header CRC
            struct.pack_into('>I', img, base + 0x800 + 32, ubi_crc(chunk[:l['data_size'] or LEB]))
            struct.pack_into('>I', img, base + 0x800 + 60,
                             ubi_crc(bytes(img[base + 0x800:base + 0x800 + 60])))
    return bytes(img)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'info':
        describe(open(sys.argv[2], 'rb').read())
    elif cmd == 'extract':
        open(sys.argv[3], 'wb').write(extract_bytes(open(sys.argv[2], 'rb').read()))
    else:
        out = replace_bytes(open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read())
        open(sys.argv[4], 'wb').write(out)
        print('[+] wrote %s (%d bytes)' % (sys.argv[4], len(out)))
