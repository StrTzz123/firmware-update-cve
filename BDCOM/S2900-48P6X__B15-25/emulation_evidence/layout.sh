#!/usr/bin/env bash
set -eu
exec >"$OUT/layout.txt" 2>&1
echo '== Input and extracted inventory (relative to lab_runs/B15-25) =='
sha256sum sample.fw
stat --printf '%n %s bytes\n' sample.fw _work/header.bin _work/tail.bin _work/unpacked/image.bin
cat "$OUT/unpack.log"
echo '== BDCO header, first 64 bytes =='
od -Ax -tx1z -N64 sample.fw
echo '== Original files (file, readelf -h) =='
file sample.fw _work/header.bin _work/chunks/00.rar _work/unpacked/image.bin _work/tail.bin
for fn in sample.fw _work/unpacked/image.bin; do
    echo "readelf -h $fn"
    readelf -h "$fn" || echo "exit=$?"
done
echo '== Original firmware identification =='
python - <<'PY'
from pathlib import Path
import struct
b=Path('_work/unpacked/image.bin').read_bytes()
tail=Path('_work/tail.bin').read_bytes()
p=0
for _ in range(2):
 tag,n=struct.unpack_from('>II',tail,p)
 print(f'tail+{p:#x}: BE32 fields {tag}, {n}; payload {n} bytes (content not printed)')
 p+=8+n
print(f'tail remainder: {len(tail)-p} bytes, uninterpreted')
for m in [b'\x7fELF', b'hsqs', b'sqsh', b'UBI#', b'-rom1fs-', b'Linux version',b'070701',b'ustar',b'\x1f\x8b\x08',b'WIND version 2.10',b'VxWorks Events',b'VxWorks 6.5',b'rtl9310',b'RTL9311',b'RTL9313']:
 print(f'{str(m):25s} image.bin count {b.count(m):4d} first offset {hex(b.find(m)) if m in b else "-":12s}  tail.bin count {tail.count(m)}')
print('Only ELF-like marker in image.bin, invalid class/data/version:',b[0x158fd08:0x158fd10].hex(' '))
print('No extracted Linux directory tree. MIPS32 big-endian flat payload inferred from entry instructions and confirmed by QEMU execution.')
print('The Applesoft BASIC label is inconsistent with the observed MIPS execution and WIND strings.')
PY
echo '== Entry instructions (Capstone, MIPS32 BE, at inferred load address) =='
python "$BASE/out/inspect_boot.py" 80010000+4c
echo '== Synthetic QEMU wrapper only (ELF fields supplied by make_elf.py) =='
file _work/boot.elf
readelf -h -l _work/boot.elf
sha256sum _work/boot.elf _work/clock.elf
echo '== Host tools =='
uname -srm
qemu-system-mips --version
qemu-system-mips -machine help
python --version
python -c 'import capstone; print("Capstone",capstone.__version__)'
command -v 7z binwalk readelf file qemu-system-mips python
