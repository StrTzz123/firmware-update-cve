"""Reinstate CramFS file modes and links lost by p7zip, then assemble rcS mount points."""
from pathlib import Path
import os, subprocess, json, shutil, stat, re
W,O=map(lambda k:Path(os.environ[k]),('W','O'))
nodes={}
for part in ('romfs','user','web','custom','logo'):
    report=subprocess.check_output(['7z','l','-slt',W/'fs'/(part+'.cramfs')]).decode('utf-8','surrogateescape')
    for entry in report.split('\n\n'):
        row=dict(s.split(' = ',1) for s in entry.splitlines() if ' = ' in s)
        if 'Mode' not in row: continue
        name=row['Path']
        assert not name.startswith('/') and '..' not in Path(name).parts
        f=W/part/name
        m=row['Mode']
        if m[0]=='l':
            target=os.fsdecode(f.read_bytes())
            f.unlink()
            f.symlink_to(target)
        elif m[0]=='c':
            dev=int(row['Size'])
            nodes[name]=[dev>>8,dev&255]
            f.unlink()
        elif m[0] in '-d':
            assert not f.is_symlink()
            f.chmod(int(''.join('0' if x=='-' else '1' for x in m[1:]),2))
        else:
            raise ValueError((name,m))
(W/'nodes.json').write_text(json.dumps(nodes,indent=2))
print('Device nodes reserved for initramfs only:',nodes)
r=W/'rootfs'
(W/'romfs').rename(r)
for part,rel in [('user','usr'),('web','mnt/web'),('custom','mnt/custom'),('logo','mnt/logo')]:
    (r/rel).rename(W/('under-'+part))
    (W/part).rename(r/rel)
print('sbin/init ->',os.readlink(r/'sbin/init'),'; bin/dvrHelper ->',os.readlink(r/'bin/dvrHelper'))
