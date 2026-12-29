#!/usr/bin/env python3
"""Validate archived runs without running the firmware. Run in the directory containing out/."""
from pathlib import Path
import json, re, hashlib, shlex, datetime
from collections import Counter
O=Path("out")
runs=json.loads((O/"runs.json").read_text())
assert json.loads((O/"boot.json").read_text())["outcome"]=="UnsupportedArch"
assert (O/'boot.log').read_bytes()==(O/'boot.json').read_bytes()
assert (O/'boot.exit').read_text().strip()=='1'
assert (O/'sample.before.sha256').read_text().split()[0]==hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest()
print('OK: sample digest and helper output')
prev=''
totals=Counter()
for tag,info in runs.items():
    d=O/tag
    assert prev<=info["start"]<=info["end"]
    prev=info["end"]
    q=shlex.split((d/'qemu.cmd').read_text())
    assert 'B02-26-'+tag in q
    assert sum('restrict=on' in x for x in q)==2
    assert sum(x.count('hostfwd=') for x in q)==2
    for p,h in info['ports'].items():
        assert any(f'hostfwd=tcp:127.0.0.1:{h}-{info["guest"]}:{p}' in x for x in q)
    if tag in ('baseline','stock','pcie'):
        assert not info['login']
        print('OK:',tag,'early stop')
        continue
    assert info["runlevel3"] and info["root_mounted"] and info["login"],tag
    assert info['stopped_by_runner'] and info['exit']==0
    assert len(info['curl'])==4
    for test in info['curl']:
        assert test['exit']!=0 and test['bytes']==0
        totals[test['exit']]+=1
    for p,h in info["ports"].items():
        host=(d/'host-ss.txt').read_text()
        assert f'127.0.0.1:{h} ' in host and f'pid={info["pid"]},' in host
        assert (d/(p+'.response')).stat().st_size==0
    if tag!='factory':
        assert len(info['guest_netstat'])>=4
        for snap in info['guest_netstat']:
            totals['snapshots']+=1
            ports={(l.split()[0],l.split()[3].rsplit(':',1)[1],l.split()[-1].split('/')[-1]) for l in snap['lines']}
            exp={('tcp','5005','ClusterDCS'),('tcp','111','portmap'),('udp','111','portmap')}
            if snap['after_manual_upgrade_server']:
                assert tag=='graphics'
                exp.add(('tcp','3800','upgraded'))
                totals['manual']+=1
            assert ports==exp,(tag,snap,ports)
    print('OK:',tag,len(info["guest_netstat"]),'snapshots,',len(info['curl']),'curl records')
print("Snapshot and curl exit counts:",dict(totals))
print('OK: time order, host and guest port separation, raw files')

