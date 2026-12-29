"""Also supply Malta versions of the OpenWrt network filtering modules and prerequisites."""
from pathlib import Path
import re,shutil
work=Path.home()/'lab_runs/B04-08/_work'
k=work/'lib/modules/4.19.0-21-4kc-malta/kernel'
mods={p.stem.replace('-','_'):p for p in k.rglob('*.ko')}
copied=set()
def add(name):
    name=name.replace('-','_')
    if name in copied: return
    if name not in mods:
        print('not a separate .ko in 4.19:',name)
        return
    p=mods[name]
    copied.add(name)
    m=re.search(rb'(?:^|\x00)depends=([^\x00]*)',p.read_bytes())
    if m:
        for dep in m[1].decode('ascii').split(','):
            if dep: add(dep)
    print(p.relative_to(k))
    shutil.copyfile(p,work/'modules'/p.name)
for name in ('llc','stp','bridge'): add(name)
for f in sorted((work/'rootfs/etc/modules.d').iterdir()):
    if re.search(r'(?:^|-)ipt(?:ables|6tables)?(?:-|$)|^nf|^42-ip6tables',f.name):
        for line in f.read_text().splitlines():
            if line.strip() and not line.startswith('#'): add(line.split()[0])
print('copied',len(copied),'modules')
