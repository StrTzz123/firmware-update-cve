#!/usr/bin/env bash
set -euo pipefail
cd "$B"
{
    file sample.fw
    7z l sample.fw
    7z x -o_work/zip sample.fw
    file _work/zip/*
    head -c 192 _work/zip/*.ubin | od -Ax -tx1z
    HOME="$W" binwalk _work/zip/*.ubin
    "$P" - <<'PY'
import pathlib,lzma
data=next(pathlib.Path('_work/zip').glob('*.ubin')).read_bytes()[112:]
image=lzma.decompress(data,format=lzma.FORMAT_ALONE)
print('Decompressed size',len(image))
pathlib.Path('_work/linux.bin').write_bytes(image)
PY
    file _work/linux.bin
    HOME="$W" binwalk _work/linux.bin
    "$P" - <<'PY'
import pathlib,lzma
z=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
image=z.decompress(pathlib.Path('_work/linux.bin').read_bytes()[5140168:],max_length=134217728)
print(len(image),image[:120],z.eof,len(z.unused_data))
assert z.eof and image.startswith(b'070701')
pathlib.Path('_work/vendor.cpio').write_bytes(image)
PY
    file _work/vendor.cpio
    strings _work/linux.bin | grep -m1 'Linux version' || true
} > "$O/extract.txt" 2>&1
cpio -itv < "$W/vendor.cpio" > "$W/list"
mkdir "$W/rootfs"
cd "$W/rootfs"
cpio --no-absolute-filenames --no-preserve-owner -idm < ../vendor.cpio 2>> "$O/extract.txt"
