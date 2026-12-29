#!/usr/bin/env bash
set -eu
exec >out/layout.txt 2>&1
cat out/start.txt out/sample.sha256 out/binwalk.txt out/unpack.log
echo '== Exact file list (unpacked, in bytes) =='
ls -ln _work/unpacked/
sha256sum _work/unpacked/*
echo '== file / readelf -h (status after each file) =='
file sample.fw _work/unpacked/*
for f in sample.fw _work/unpacked/{system,rom,bootstrap}.bin; do
  echo "readelf -h $f"
  rc=0; readelf -h "$f" || rc=$?
  echo "exit=$rc"
done
echo '== Header, big-endian words at 0x08-0x17: entry/load/size/offset =='
od -Ax -tx1z -N48 sample.fw
echo '== Embedded identifiers only (static, not console) =='
for f in _work/unpacked/{system,rom,bootstrap}.bin; do
  echo "$f"
  LC_ALL=C strings -a -tx -n 5 "$f" | grep -Ei 'VxWorks(5| System Boot|$)|BCM56218|P3314|EPON OLT|MIPS32|^ *[0-9a-f]+ 5\.5\.1$' | head -25 || :
done
"$PY" - <<'PY'
import capstone as cs
from pathlib import Path
print('== Raw MIPS32, big-endian. Addresses for ROM and bootstrap are boot mapping assumptions. ==')
md = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)
for name,base,n in [('system',0x80008000,0x4c),('rom',0xbfc00000,16),('bootstrap',0x84000000,0x54)]:
    d=Path('_work/unpacked/'+name+'.bin').read_bytes()
    print(name, 'signature counts (not filesystem validation)',{k:d.count(k) for k in (b'\x7fELF',b'hsqs',b'sqsh',b'-rom1fs-',b'070701',b'UBI#')})
    for i in md.disasm(d[:n],base):
        print(f'0x{i.address:08x}  {i.bytes.hex()}  {i.mnemonic} {i.op_str}')
PY
echo '== Server toolchain =='
qemu-system-mips --version
qemu-system-mips -machine help
qemu-system-mips -cpu help
"$PY" -c 'import sys,capstone,unicorn;print(sys.version, "capstone",capstone.__version__, "unicorn",unicorn.__version__)'
echo '== Additional image checks and selected identifiers (NOT observed endpoints) =='
grep -E 'VxWorks|WIND kernel' out/binwalk-system.txt
"$PY" - <<'PY'
from pathlib import Path
system=Path('_work/unpacked/system.bin').read_bytes()
for sig in [b'index.asp\0',b'/index.asp\0',b'olt.blob\0',b'load_eprom_file fail!',b'BCM56218_A0\0',b'WIND version',b'VxWorks5.5.1']:
    print(hex(system.find(sig)),repr(sig))
print('BCM ID table entry',system[0xfc2430-0x8000:0xfc2430-0x8000+16].hex(' ',4))
boot=Path('_work/unpacked/bootstrap.bin').read_bytes()
pos=boot.find(b'\x7fELF')
print('Only bootstrap ELF magic is followed by invalid class 0, then literal text',hex(pos),repr(boot[pos:pos+24]))
PY
