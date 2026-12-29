from pathlib import Path
from subprocess import run, check_output
import re, hashlib
base=Path('_work/system')
image='_work/system.img'
def dump(p):
    local=base/p
    if local.is_file(): return
    assert re.fullmatch(r'(bin|lib)/[a-zA-Z0-9_+.\-]+',p)
    local.parent.mkdir(exist_ok=True,parents=True)
    run(['debugfs','-R',f'dump /{p} {local}',image],check=True)
    assert local.read_bytes()[:4]==b'\x7fELF',p
    local.chmod(0o755 if p.startswith('bin/') else 0o644)
    print(hashlib.sha256(local.read_bytes()).hexdigest(),p,flush=True)
    dyn=check_output(['readelf','-d',local]).decode()
    for name in re.findall(r'Shared library: \[([^\]]+)\]',dyn):
        dump('lib/'+name)
for p in ['bin/linker','bin/mksh','bin/logwrapper','lib/libc.so','lib/libm.so','lib/libdl.so','lib/libstdc++.so','lib/libz.so','lib/liblog.so','lib/libtinyalsa.so','lib/libutils.so','lib/libbinder.so']:
    dump(p)
