#!/usr/bin/env python3
"""Check captured bytes and summarize guest observations separately from host listeners."""
import json, re
from pathlib import Path
o=Path('out')
j=json.loads((o/'boot.json').read_text())
print('helper:',j.get('outcome'),'exit',(o/'boot.exit').read_text().strip())
print('vendor kernel console:',(o/'vendor-console.log').stat().st_size,'bytes')
for d in (o,o/'diagnostic',o/'factory'):
    r=json.loads((d/'run.json').read_text())
    serial=(d/'console.log').read_bytes()
    assert r['finished'] and b'[lab] FINISHED' in serial and 'returncode' in r
    print('\n',d,'PID',r['pid'],'start',r['start'],'end',r['end'],'QEMU exit',r['returncode'])
    print('guest',r['guest'],'guest port -> 127.0.0.1 port',r['guest_to_host'])
    net=(d/'netstat.txt').read_bytes()
    assert len(r['probes'])==6
    for stage in ('early','middle','late'):
        part=net.split(('[lab] NETSTAT '+stage).encode(),1)[1].split(('[lab] SOCKETS '+stage).encode(),1)[0]
        assert part and part in serial
        print(stage)
        for row in part.splitlines():
            if row.startswith((b'tcp',b'udp')): print(row.decode('ascii','replace'))
        for port in (80,443):
            p,=[i for i in r['probes'] if i['stage']==stage and i.get('guest_port')==port]
            assert p['host_port']==r['guest_to_host'][str(port)]
            tag=f'{stage}-{port}'
            raw=(d/(tag+'.http')).read_bytes()
            trace=(d/(tag+'.curl')).read_bytes()
            assert len(raw)==p['bytes'] and trace and trace+raw in (d/'probes.txt').read_bytes()
            print('  curl',tag,'rc',p['rc'],'bytes',len(raw))
data=(o/'factory/console.log').read_bytes()
for name in ('MW_MWARE00.log','MW_DRV00.log','ISP_ALG00.log','ISP_IMG00.log'):
    tag=b'/tmp/'+name.encode()
    x=re.search(rb'(?ms)^\[lab\] LOG '+re.escape(tag)+rb'\r?\n(.*?)^\[lab\] ENDLOG '+re.escape(tag),data)
    if x: (o/'factory'/name).write_bytes(x.group(1))
for s in [b'mwareserver wait rc=',b'DRV_Load Base fail',b'Open /dev/manuparse failed',b'Product Info Init Fail!']:
    line=next((l for l in data.splitlines() if s in l),None)
    if line: print(line.decode('utf8','replace'))
print('Verified 3 runs, 9 netstat snapshots, 18 curl captures.')
