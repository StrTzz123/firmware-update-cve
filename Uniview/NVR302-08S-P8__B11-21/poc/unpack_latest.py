"""B11-21 scratch: parse Program.bin header/component table and rebuild the YAFFS2 images.

usage: python -I unpack_latest.py <Program.bin> <out_dir>
"""
import hashlib
import struct
import sys
from collections import defaultdict
from pathlib import Path

src = Path(sys.argv[1])
out = Path(sys.argv[2])
d = src.read_bytes()


def safe_name(raw):
    s = raw.split(b"\0")[0].decode()
    if not s or s in (".", "..") or "/" in s:
        raise ValueError(s)
    return s


def yaffs(buf, base):
    """Reassemble a raw YAFFS2 dump (2048 B page + 64 B OOB, packed tags at +2050)."""
    assert buf.startswith(b"YFSS!V10"), buf[:8]
    assert len(buf) % 2112 == 0, len(buf) % 2112
    base.mkdir()
    paths = {1: base}
    heads = {}
    parts = defaultdict(dict)
    for k in range(0, len(buf), 2112):
        seq, obj, chunk, n = struct.unpack_from("<4I", buf, k + 2050)
        if seq == 0xFFFFFFFF:
            continue
        if chunk == 0:
            heads[obj] = buf[k : k + 512]
        else:
            assert 0 < n <= 2048 and chunk not in parts[obj]
            parts[obj][chunk] = buf[k : k + n]
    for obj, h in sorted(heads.items()):
        if obj == 1:
            continue
        typ, parent = struct.unpack_from("<II", h)
        p = paths[parent] / safe_name(h[10:266])
        mode = struct.unpack_from("<I", h, 268)[0] & 0o777
        if typ == 3:
            p.mkdir()
            paths[obj] = p
        elif typ == 1:
            size = struct.unpack_from("<I", h, 292)[0]
            data = b"".join(parts[obj][i] for i in sorted(parts[obj]))
            assert size == len(data), (p, size, len(data))
            with p.open("xb") as f:
                f.write(data)
            p.chmod(mode | 0o400)
            print(f"    file {obj} {p.name} {size} sha256 {hashlib.sha256(data).hexdigest()}")
        elif typ == 2:
            target = h[300:460].split(b"\0")[0].decode()
            p.symlink_to(target)
            print(f"    symlink {p.name} -> {target}")
        elif typ == 5:
            print(f"    dev node {p.name} (skipped)")
        else:
            raise ValueError((p, typ))


print("header[0x0:0x40] =", d[:0x40].split(b"\0")[0].decode())
print("compat[0x100:0x1a0] =", d[0x100:0x1A0].split(b"\r")[0].decode())
count = struct.unpack_from("<I", d, 2048)[0]
print("table@0x800 count =", count)
for i in range(count):
    off = 2052 + i * 144
    raw, size, offset, flash, extra = struct.unpack_from("<128sIIII", d, off)
    name = safe_name(raw)
    print(f"[{i:2d}] @{off:#06x} {name:<26} size={size:<9} file_off={offset:<9} flash={flash:#010x} extra={extra:#x} tail={d[off+148:off+144+0]!r}")
out.mkdir(parents=True, exist_ok=True)
for i in range(count):
    off = 2052 + i * 144
    raw, size, offset, flash, _ = struct.unpack_from("<128sIIII", d, off)
    name = safe_name(raw)
    if not size:
        continue
    data = d[offset : offset + size]
    assert len(data) == size
    (out / name).write_bytes(data)
    if name in ("program.img", "activex.img") and data.startswith(b"YFSS!V10"):
        print(f"  {name}:")
        yaffs(data, out / name[:-4])
