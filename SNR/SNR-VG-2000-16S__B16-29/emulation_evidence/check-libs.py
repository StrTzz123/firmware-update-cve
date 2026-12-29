import pathlib, subprocess, re
root = pathlib.Path('_work')
shared = sorted((root/'guest/lib').glob('*.so*'))
def syms(elf):
    for line in subprocess.check_output(['readelf','--dyn-syms','-W',elf],text=True).splitlines():
        fields=line.split()
        if len(fields) < 8 or not re.fullmatch(r'\d+:',fields[0]): continue
        yield fields[6], fields[4], fields[7].split('@')[0]
defined={name for so in shared for index,bind,name in syms(so) if index!='UND' and bind in ('GLOBAL','WEAK','UNIQUE')}
print('Providers before any placeholders:', ', '.join(so.name for so in shared))
failed=False
for elf in (root/'firmware.bin',root/'rootfs/libcodecarm.so'):
    required={name for index,bind,name in syms(elf) if index=='UND' and bind=='GLOBAL'}
    print(elf,'required GLOBAL',len(required),'unresolved by symbol name:',sorted(required-defined))
    if required-defined: failed=True
print('Name comparison only. Does not model dynamic lookups, library initializers, symbol versions, hardware or ABI behavior.')
if failed: raise SystemExit(1)
