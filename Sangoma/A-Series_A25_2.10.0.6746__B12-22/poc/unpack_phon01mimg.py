#!/usr/bin/env python3
"""B12-22 (Sangoma A25 2.10.0.6746, PHON01MIMG ".z" container) -- independent unpacker.

Python stdlib only.  Usage:  python -I unpack_phon01mimg.py <firmware.z> <outdir>
Writes <outdir>/layout.txt and extracts everything below <outdir>/x/:
  x/rootfs, x/font, x/backup          RFS1 volumes as stored;  x/expanded/...  decoded .lz/.gz resources (suffix stripped)
  x/image.bin, x/backup.rfs          decoded LZMA entries;    x/etc_tar/...   members of the CA bundle etc.tar.gz
The firmware file is only read, never modified.

Container layout (verified against the real file, all big-endian):
  0x000  magic "+<_>)<(>*<&>^<%>" , 0x10..0x32 unparsed 16-byte value + spaces
  0x032  "PHON01MIMG" , 0x03C version "2c1621"
  0x042  segment RFS_HTML : 36-byte header (u32 len=32+vol_len, name[12], u32 vol_len, value[16]) + RFS1 volume
  0x0DB186  1 unparsed byte (0x30)
  0x0DB187 segment RFS_FONT : same header format + RFS1 volume
  0x1784DB entry "image.z"  : 92-byte header + dsize bytes (5-byte LZMA1 props + raw LZMA1 stream)
  0x3AC013 u32 (length of the remaining entry = rest of file - 4)
  0x3AC017 entry "backup.mmiset" : 92-byte header + dsize bytes (props + stream) ; ends at EOF
Entry header (92 bytes): tag[4] ("3P\0\x05"/"3Q\0\x05"), u32 0, u32 id, u32 dsize, u32 usize,
                         name[64] @+20, u32 @+84, u32 @+88, props[5] @+92
RFS1 inode (36 bytes): u32 size, u16 mode (0x41ff dir / 0x81b6 file), ... ; data @+36.
RFS1 directory data: records { u32 inode_offset, u8 type (1 = "."/"..", 0xff dir, 0xb6 file),
                               u8 namelen, name, pad to 4 }.  File names live only in these records.
"""
import sys, struct, hashlib, lzma, gzip, io, tarfile
from pathlib import Path

fw_path = Path(sys.argv[1])
out = Path(sys.argv[2])
X = out / 'x'
X.mkdir(parents=True, exist_ok=True)
lines = []


def log(*a):
    s = ' '.join(str(v) for v in a)
    lines.append(s)
    print(s)


def u32(b, o):
    return struct.unpack_from('>I', b, o)[0]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def lzma1(props_and_stream):
    """5-byte LZMA1 properties followed by a raw stream with no end marker / length field."""
    assert props_and_stream[:5] == b'\x5d\x00\x00\x10\x00', props_and_stream[:5].hex()
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_RAW,
                                filters=[dict(id=lzma.FILTER_LZMA1, dict_size=1 << 20, lc=3, lp=0, pb=2)])
    return dec.decompress(props_and_stream[5:], max_length=64 * 1024 * 1024)


def wr(rel, blob):
    dest = X / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(blob)
    return dest


def rfs1(vol, base, root, stats, quiet=False):
    """Walk an RFS1 volume. base = file offset of the volume (for logging); root = extraction subdir."""
    seen = set()

    def inode(off, rel):
        assert off not in seen, off
        seen.add(off)
        size, mode = struct.unpack_from('>IH', vol, off)
        start, end = off + 36, off + 36 + size
        assert end <= len(vol)
        if mode == 0x41ff:                                   # directory
            stats['dirs'] += 1
            idx = start
            while idx + 6 <= end:
                eoff, etype, n = struct.unpack_from('>IBB', vol, idx)
                name = vol[idx + 6:idx + 6 + n].decode('ascii')
                idx = (idx + 6 + n + 3) & ~3
                if name in ('.', '..'):
                    assert etype == 1
                    continue
                # record type = low byte of the inode mode (0xff = dir 0x41ff, 0xb6 = file 0x81b6)
                assert etype in (0xff, 0xb6), (hex(etype), name)
                assert struct.unpack_from('>H', vol, eoff + 4)[0] & 0xff == etype, (hex(etype), name)
                inode(eoff, rel / name)
            return
        assert mode == 0x81b6, hex(mode)                    # regular file
        stats['files'] += 1
        data = vol[start:end]
        dest = wr(rel, data)
        if not quiet:
            log(f'  inode=vol+{off:#09x} data=vol+{start:#09x} file={base + start:#08x} size={size:8d} {rel}')
        exp = None
        note = ''
        if dest.suffix == '.lz' and data[:4] in (b'3P\x00\x05', b'3Q\x00\x05'):
            exp = lzma1(data[92:])                            # entry header (92) + props/stream
        elif dest.suffix == '.gz':
            if data[:2] == b'\x1f\x8b':
                exp = gzip.decompress(data)
            elif data[:2] == b'\x11\x11':                     # gzip magic replaced by 11 11
                exp = gzip.decompress(b'\x1f\x8b' + data[2:])
                note = (f'!! gzip magic stored as {data[:2].hex()} (not 1f8b); raw deflate stream '
                        f'starts at file offset {base + start + 10:#x}')
        if exp is not None:
            stats['expanded'] += 1
            wr(Path('expanded') / rel.with_suffix(''), exp)      # decoded copy without the .lz/.gz suffix
            if not quiet:
                log(f'    -> {len(exp)} bytes sha256 {sha(exp)}' + ('  ' + note if note else ''))

    inode(4, Path(root))


src = fw_path.read_bytes()
assert sha(src) == 'c2497b44cd269e9f44ec5dc514e49866355354cac0136e84f45c7325195b0dc1'
log(f'file {fw_path.name}: {len(src)} bytes, sha256 {sha(src)}')
log(f'0x000 magic {src[:16]!r}; 0x10..0x32 {src[0x10:0x32].hex()}')
log(f'0x032 {src[0x32:0x3c].decode()}  0x03C version {src[0x3c:0x43].split(bytes([0]))[0].decode()}')

p = 0x42
for tag, root in (('RFS_HTML', 'rootfs'), ('RFS_FONT', 'font')):
    length, vol_len = u32(src, p), u32(src, p + 16)
    name = src[p + 4:p + 16]
    assert name.rstrip(b' ') == tag.encode() and length == 32 + vol_len
    end = p + 4 + length
    log(f'segment {tag:8s} header={p:#08x} len={length:#x} vol_len={vol_len:#x} value16={src[p + 20:p + 36].hex()} '
        f'RFS1=[{p + 36:#x},{end:#x}) magic={src[p + 36:p + 40]!r}')
    st = dict(files=0, dirs=0, expanded=0)
    rfs1(src[p + 36:end], p + 36, root, st, quiet=(tag == 'RFS_FONT'))
    log(f'  totals {root}: {st}')
    p = end
    if tag == 'RFS_HTML':
        log(f'byte between segments [{p:#x}] = {src[p]:#04x} ({chr(src[p])!r}) -- unparsed')
        p += 1

blobs = {}
for name in ('image.z', 'backup.mmiset'):
    if name == 'backup.mmiset':
        log(f'u32 @ {p:#x} = {u32(src, p)}  (length of the remaining entry == filelen-p-4 = {len(src) - p - 4})')
        assert u32(src, p) == len(src) - p - 4
        p += 4
    h = src[p:p + 92]
    zero, ident, dsize, usize = struct.unpack_from('>IIII', h, 4)
    assert h[20:84].split(b'\0')[0].decode() == name and zero == 0
    log(f'entry {name}: header={p:#08x} tag={h[:4]!r} id={ident:#010x} dsize={dsize} usize={usize} '
        f'field84={h[84:88].hex()} field88={h[88:92].hex()} props={src[p + 92:p + 97].hex()} '
        f'props+stream=[{p + 92:#x},{p + 92 + dsize:#x})')
    raw = lzma1(src[p + 92:p + 92 + dsize])
    is_elf = raw[:4] == bytes([0x7f]) + b'ELF'
    log(f'  decoded {len(raw)} bytes sha256 {sha(raw)}  (ELF magic present: {is_elf})')
    blobs[name] = raw
    p = p + 92 + dsize
log(f'end of last entry = {p:#x}; file length = {len(src):#x} (equal: {p == len(src)})')
assert p == len(src)

wr('image.bin', blobs['image.z'])
wr('backup.rfs', blobs['backup.mmiset'])
log('--- RFS1 volume inside backup.mmiset -> backup/')
st = dict(files=0, dirs=0, expanded=0)
rfs1(blobs['backup.mmiset'], 0, 'backup', st)
log(f'  totals backup: {st}')

# the CA bundle: the RFS1 entry whose name is etc.tar.gz (gzip magic obfuscated)
raw_gz = (X / 'rootfs/etc.tar.gz').read_bytes()
log(f'--- rootfs/etc.tar.gz: {len(raw_gz)} bytes, first 16 bytes {raw_gz[:16].hex()}')
tar_bytes = gzip.decompress(b'\x1f\x8b' + raw_gz[2:])
log(f'gunzip (after restoring 1f8b magic) -> {len(tar_bytes)} bytes, sha256 {sha(tar_bytes)}')
tf = tarfile.open(fileobj=io.BytesIO(tar_bytes), mode='r:')
for m in tf.getmembers():
    data = tf.extractfile(m).read() if m.isfile() else b''
    if m.isfile():
        wr(Path('etc_tar') / m.name, data)
    log(f'  tar {m.name:40s} mode={oct(m.mode)} size={m.size:6d}' + (f' sha256={sha(data)}' if m.isfile() else ''))
(out / 'layout.txt').write_text('\n'.join(lines) + '\n')
