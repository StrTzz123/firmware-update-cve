#!/usr/bin/env python3
"""Check raw evidence against the read-only input and extracted index before cleanup."""
from pathlib import Path
import json,hashlib,sys
O=Path('out')
R=Path('_work/vol/4294967295/rootfs')
idx=(R/'webroot/index.html').read_bytes()
print('index.html',len(idx),'bytes sha256',hashlib.sha256(idx).hexdigest())
for d in ('base','ram','post'):
    a=O/d
    if not a.exists(): continue
    assert (a/'run.exit').read_text().strip()=='0'
    data=(a/'console.log').read_bytes()
    assert b'leaving /etc/rc.d/S099local' in data and b'==LAB_END_after==' in data
    for f in ('netstat.txt','netstat-after.txt'):
        assert (a/f).read_bytes() in data
    print(d,'console OK, S099local and two netstat snapshots. Guest ports:',(a/'ports.json').read_text().strip())
    for x in sorted(a.glob('*.http')):
        raw=x.read_bytes()
        if raw:
            print(x,len(raw),raw.splitlines()[0].decode())
            if x.name.endswith('-0.http') and b' 200 ' in raw.splitlines()[0]:
                assert raw.split(b'\r\n\r\n',1)[1]==idx
                print('HTTP body matches extracted index.html')
        else: print(x,x.with_suffix('.stderr').read_text().strip())
for a in (O,O/'harness'):
    f=a/'boot.json'
    if not f.exists():continue
    info=json.loads(f.read_bytes())
    print(f,info['outcome'],info.get('host_port'))
    if info.get('probes') and 'resp_head' in info['probes'][0]:
        raw=info['probes'][0]['resp_head'].encode('latin1')
        if raw.startswith(b'HTTP/1.0 200'):
            assert raw.split(b'\r\n\r\n',1)[1]==idx
            print('GET / matches extracted index.html')
    if a.name=='harness':
        assert (a/'get-80-0.http').read_bytes().split(b'\r\n\r\n',1)[1]==idx
        print('Additional curl body matches index.html')
