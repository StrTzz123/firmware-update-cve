#!/usr/bin/env python3
"""1 GiB emulated eMMC image, same layout as the Codex boot record (final-card.sh):
MBR: p2 @4 MiB (380 MiB, ext4 rootfs A), p3 @384 MiB (380 MiB, rootfs B),
p4 extended @764 MiB, p5 @768 MiB (192 MiB, /data). Both rootfs slots are the unmodified
v2.94 image bytes from the vendor .swu."""
import shutil
import struct
import sys
from pathlib import Path

M = 1 << 20


def rec(typ, start, size):
    return struct.pack('<B3sB3sII', 0, b'\xfe\xff\xff', typ, b'\xfe\xff\xff', 2048 * start, 2048 * size)


def main(w):
    w = Path(w)
    with open(w / 'card.img', 'wb') as f:
        f.truncate(1024 * M)
        f.seek(446)
        f.write(bytes(16) + rec(0x83, 4, 380) + rec(0x83, 384, 380) + rec(0x0f, 764, 260) + b'\x55\xaa')
        f.seek(764 * M + 446)
        f.write(rec(0x83, 4, 192) + bytes(48) + b'\x55\xaa')
        for pos, n, num in [(4, 'venus.ext4', 2), (384, 'venus.ext4', 3), (768, 'data.ext4', 5)]:
            print(f'p{num} start {pos} MiB: {n}, {Path(n).stat().st_size} bytes')
            f.seek(pos * M)
            with open(w / n, 'rb') as rf:
                shutil.copyfileobj(rf, f, 2 * M)


if __name__ == '__main__':
    main(sys.argv[1])
