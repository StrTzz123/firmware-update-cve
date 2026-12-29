#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
{
sha256sum sample.fw
stat -L -c '%n %s bytes' sample.fw
head -c 256 sample.fw | od -Ax -tx1z
cat out/unpack.log
echo '--- Flat extraction staging directory (not a Linux filesystem) ---'
find _work/rootfs -type f -printf '%p %s bytes\n' | sort
file -L sample.fw _work/rootfs/*
for f in _work/rootfs/part{1,3}.bin; do
  echo "readelf -h $f"
  readelf -h "$f" || echo "readelf exit $?"
  head -c 128 "$f" | od -Ax -tx4
done
python - <<'PY'
from pathlib import Path
import capstone
dis=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_ARM|capstone.CS_MODE_LITTLE_ENDIAN)
for name in ('part1.bin','part3.bin'):
 data=Path('_work/rootfs',name).read_bytes()
 print('---',name,'signature counts ---')
 for sig in [b'\x7fELF',b'hsqs',b'sqsh',b'070701',b'070702',b'\x1f\x8b\x08',b'\x27\x05\x19\x56',b'Linux version ',b'BusyBox',b'/sbin/init',b'\xd0\x0d\xfe\xed']:
  print(repr(sig),data.count(sig))
 print('--- ARM32 A32 little endian, file offsets ---')
 for ins in dis.disasm(data[:0x44 if name=='part1.bin' else 0x58],0):
  print('%08x  %-10s %-9s %s'%(ins.address,ins.bytes.hex(),ins.mnemonic,ins.op_str))
PY
strings -a -t x -n 5 _work/rootfs/part1.bin | grep -Ei 'krn/monitor/systemname|dda/armada/|bsp: Marvell|YAMAHA RTX830|ENEA OSE|OSE [0-9]+\.[0-9]|ARMV7SF_32-ENEAOSEY' | cut -c1-240 | sed -n '1,36p'
} >out/layout.txt 2>&1
