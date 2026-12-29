#!/usr/bin/env python3
"""Tool for the SigmaStar-style `CAKJFQSJ` update container used by BirdDog MAKI Live
(BD_MAKI_Live_FW6.1.116.img) and consumed on the device by /app/service/upgradeimg.

Container layout (offsets are those of the extracted .img, 69,443,816 bytes):

  0x00  char[8]  magic "CAKJFQSJ"
  0x08  u32      unknown (0x3f02aa89)  -- not checked by upgradeimg (see report)
  0x0c  u32      unknown (0x0423a0d0)
  0x10  char[8]  version string "6.1.116"
  0x18  records, until end of file:
          char name[64] | u32 size | zero pad up to 128 bytes | u8 data[size]

The first record is `upgrade.xml` (the manifest read by upgradeimg), followed by one
record per `<Part SelectFile="...">`. There is no signature, MAC or trailer anywhere in
the container, so a record can be replaced byte-for-byte without touching any check.

Usage:
  cakj.py list        <img>
  cakj.py extract     <img> <outdir>
  cakj.py rebuild-xml <img> <new-upgrade.xml> <out.img>
"""
import hashlib
import struct
import sys
from pathlib import Path

MAGIC = b"CAKJFQSJ"
HDR = 24
REC = 128


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def records(img):
    b = Path(img).read_bytes()
    if b[:8] != MAGIC:
        sys.exit(f"{img}: bad magic {b[:8]!r}")
    hdr = dict(f1=struct.unpack_from('<I', b, 8)[0], f2=struct.unpack_from('<I', b, 12)[0],
               version=b[16:24].split(b'\0')[0].decode('latin-1'))
    out = []
    i = HDR
    while i < len(b):
        name = b[i:i + 64].split(b'\0')[0].decode('latin-1')
        size = struct.unpack_from('<I', b, i + 64)[0]
        data = b[i + REC:i + REC + size]
        if len(data) != size:
            sys.exit(f"truncated record {name} at {i:#x}")
        out.append((i, name, size, b[i:i + REC], data))
        i += REC + size
    if i != len(b):
        sys.exit(f"{len(b) - i} trailing bytes after last record")
    return b[:HDR], hdr, out


def cmd_list(img):
    hdr, h, recs = records(img)
    print(f"magic={hdr[:8]!r} f1={h['f1']:#010x} f2={h['f2']:#010x} version={h['version']!r}")
    for off, name, size, _, data in recs:
        print(f"{off:#010x}  data@{off + REC:<10d}  {size:<10d}  sha256={sha256(data)}  {name}")


def cmd_extract(img, outdir):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    _, _, recs = records(img)
    # record names repeat (`FlashPart` x5), so prefix every file with its record index
    for idx, (_, name, size, _, data) in enumerate(recs):
        fn = out / f"{idx}_{name}"
        fn.write_bytes(data)
        print(f"{fn.name}: {size} bytes sha256={sha256(data)}")


def cmd_rebuild_xml(img, new_xml, out_img):
    """Replace ONLY the `upgrade.xml` record; every other record is copied verbatim."""
    hdr, h, recs = records(img)
    new = Path(new_xml).read_bytes()
    out = bytearray(hdr)
    changed = 0
    for _, name, size, head, data in recs:
        if name == "upgrade.xml":
            assert head[68:] == b'\0' * 60, "unexpected padding in upgrade.xml record header"
            head = head[:64] + struct.pack('<I', len(new)) + head[68:]
            data, changed = new, changed + 1
        out += head + data
    assert changed == 1
    Path(out_img).write_bytes(out)
    _, _, recs2 = records(out_img)
    same = sum(1 for a, b in zip(recs, recs2) if a[1] != 'upgrade.xml' and a[4] == b[4])
    print(f"source  {img}: sha256={sha256(Path(img).read_bytes())}")
    print(f"output  {out_img}: sha256={sha256(out)} size={len(out)}")
    print(f"records byte-identical to the vendor image (excluding upgrade.xml): {same}/{len(recs) - 1}")


if __name__ == '__main__':
    a = sys.argv[1:]
    try:
        {'list': cmd_list, 'extract': cmd_extract, 'rebuild-xml': cmd_rebuild_xml}[a[0]](*a[1:])
    except (IndexError, KeyError):
        sys.exit(__doc__)
