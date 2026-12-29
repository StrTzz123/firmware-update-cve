#!/usr/bin/env bash
set -eu
export LC_ALL=C
printf 'B14-15  |  Remote Linux  |  '
date -Is
printf 'Working directory: %s\n\n' "$PWD"
printf '== Selected input, container and reconstructed main program ==\n'
sha256sum sample.fw _work/unzip/*.bin _work/{header,tail}.bin _work/payload/firmware.bin
printf '\n== file and readelf -h (raw output) ==\n'
file -L sample.fw _work/unzip/*.bin _work/{header,tail}.bin _work/payload/firmware.bin
for path in _work/unzip/*.bin _work/payload/firmware.bin; do
    echo "\$ readelf -h $path"
    readelf -h "$path" 2>&1 || echo "readelf exit=$?"
done
cat <<'EOF'

== Architecture assessment ==
MIPS32, big-endian, monolithic VxWorks image. No usable ELF header, Linux init or separate rootfs detected.
The file(1) Applesoft match on the raw image is inconsistent with both the instruction stream and the actual MIPS execution trace.
The two 0x80010000 words in the BDCO header are interpreted as load address and entry PC.
Use a physical address of 0x00010000 for the raw loader and virtual PC 0x80010000 (KSEG0).
See out/*/trace.log and monitor.txt for the executed MIPS entry and MMIO.
EOF
od -Ax -tx1z -N 64 _work/header.bin
od -Ax -tx1z -N 80 _work/payload/firmware.bin
python - <<'PY'
from pathlib import Path
from struct import unpack_from
import capstone as cs
d=Path('_work/payload/firmware.bin').read_bytes()
tail=Path('_work/tail.bin').read_bytes()
print('\n== Entry (Capstone, MIPS32 BE) ==')
dis=cs.Cs(cs.CS_ARCH_MIPS,cs.CS_MODE_MIPS32|cs.CS_MODE_BIG_ENDIAN)
for i in dis.disasm(d[:76],0x80010000):
    print(f'{i.address:#010x}  {i.bytes.hex()}  {i.mnemonic:10s} {i.op_str}')
print('\n== Selected firmware ASCII markers, offsets relative to firmware.bin ==')
for sig in (b'WIND version 2.10',b'VxWorks Events',b'VxWorks 6.5',b'2928E_MIPS34KC',b'RTL9301_3x8218D_4XGE_2928_P'):
    print(hex(d.index(sig)),sig.decode())
print('\n== Signature checks ==')
for pat in [b'hsqs',b'sqsh',b'-rom1fs-',b'070701',b'\x7fELF']:
    print(repr(pat), d.count(pat))
k=d.find(b'\x7fELF')
if k>=0:print(hex(k),repr(d[k:k+36]),'EI_CLASS=0 and EI_DATA=0; embedded constant only, not an ELF header.')
print('\n== Selected non-secret tail metadata (static bytes only) ==')
pos=0
for part in tail.splitlines(keepends=True):
    line=part.rstrip(b'\r\n')
    if line.startswith((b'interface vlan ',b' ip address ',b'  ip address ',b'ip http server',b'littleVer=',b'bigVer=',b'BD_2928E_')):
        print(hex(pos), line.decode('ascii',errors='replace'))
    pos+=len(part)
print('Offsets relative to tail.bin. Multiple config fragments, no runtime address inferred.')
print('\n== Boot peripherals, firmware instructions at selected addresses ==')
for a,n in [(0x800102f8,0x44),(0x8001053c,16),(0x80017fd4,100),(0x800180c4,28),(0x800114b4,40),(0x80011f28,48)]:
    print()
    for i in dis.disasm(d[a-0x80010000:a-0x80010000+n],a):
        print(f'{i.address:#010x}  {i.mnemonic:10s} {i.op_str}')
print('\nIP7 dispatch table entry (mask, vector, mask, extra) at 0x814ba088:', [hex(x) for x in unpack_from('>4I',d,0x14aa088)])
PY
printf '\n== Image inventory, relative to run directory (bytes, path) ==\n'
stat -Lc '%10s %n' sample.fw _work/unzip/*.bin _work/header.bin _work/rar/*.rar _work/payload/firmware.bin _work/tail.bin
printf '\n== BDCO block table; every RAR contains one .temp, length & CRC checked ==\n'
cat out/parts.txt
printf '\n== ZIP listing and extraction ==\n'
cat out/archive.txt
printf '\n== Remote tools ==\n'
uname -srm
for tool in 7z binwalk readelf file python qemu-system-mips ss curl gcc; do command -v "$tool"; done
python -V
python -c 'import capstone; print("Capstone",capstone.__version__)'
file --version | head -n 1
readelf --version | head -n 1
qemu-system-mips --version
qemu-system-mips -machine help
qemu-system-mips -cpu help
