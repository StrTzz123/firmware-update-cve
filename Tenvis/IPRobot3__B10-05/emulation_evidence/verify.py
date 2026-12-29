#!/usr/bin/env python3
"""Check byte-level output and process lifetimes without opening any new sockets."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,re
b=Path.cwd()
o=Path(os.environ.get('B10_OUT',b/'out'))
tools=json.loads((o/'boot.json').read_text())
print('probe:',tools['outcome'],'exit:',(o/'boot.status').read_text().strip())
assert (o/'boot.json').read_bytes()==(o/'boot.log').read_bytes()
assert (o/'boot.status').read_text().strip()=='1'
assert tools['outcome']=='UnsupportedArch'
runs=[]
for path in [*o.glob('vm.json'),*o.glob('*/vm.json')]:
    if path.parent!=o and path.parent.name.startswith('replay_'): continue
    d=json.loads(path.read_text())
    runs.append((d['start'],path.parent,d))
assert runs, 'No VM results present'
end=None
for start,folder,d in sorted(runs):
    assert end is None or datetime.fromisoformat(start)>=end
    end=datetime.fromisoformat(d['end'])
    print(start,folder.name,d['mode'],'pid',d['pid'],'exit',d['qemu_exit'],'end',d['end'])
    assert d['qemu_exit']==0 and d['poweroff']
    c=(folder/'console.log').read_bytes()
    assert b'Power down' in c
    for r in d['requests']:
        raw=(folder/(r['name']+'.http')).read_bytes()
        err=(folder/(r['name']+'.stderr')).read_bytes()
        assert len(raw)==r['bytes']
        print(' ',r['name'],'curl',r['exit'],'bytes',len(raw),r['first_line'] or err.decode().strip())
        if d['mode']=='static':
            headers,body=raw.split(b'\r\n\r\n',1)
            assert b'200 OK' in headers.splitlines()[0]
            filename=r['url'].lstrip('/') or 'index.html'
            target=(b/'_work/rootfs/mnt/mtd/ipc/web'/filename).read_bytes()
            assert body==target
            print('   matches recovered',filename,'body bytes',len(body),'sha256',hashlib.sha256(body).hexdigest())
    if folder.name!='first':
        assert (folder/'netstat.txt').read_bytes().count(b'Active Internet connections')==d['netstat_blocks']>0
    assert not re.search(rb'(?m)^'+str(d['pid']).encode()+rb'\s', (folder/'pgrep.after.txt').read_bytes())
print('PASS: one VM at a time, guests powered down, response lengths and static content verified.')
