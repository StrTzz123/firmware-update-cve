#!/usr/bin/env python3
"""Summarize observed results, preserve per-attempt logs, and check time ordering."""
from datetime import datetime
from pathlib import Path
import json, shutil, hashlib
o=Path('out')
names=['01-vendor','02-network','03-profile','04-board','05-labid']
r={'first_probe':json.loads((o/'boot.json').read_text()), 'primary_run':'02-network', 'runs':[]}
previous=None
for name in names:
    disk=o/name
    d=json.loads((disk/'run.json').read_text())
    start=datetime.fromisoformat(d['start'])
    end=datetime.fromisoformat(d['end'])
    assert previous is None or start>=previous, 'Overlapping VMs'
    assert start<end
    previous=end
    console=(disk/'console.log').read_bytes()
    net=(disk/'netstat.txt').read_text(errors='replace')
    guest=(disk/'guest.log').read_bytes()
    ss=(disk/'host-ss.txt').read_text()
    d['guest_bootinit']=b'GM8139 boot init process' in console
    d['engineer_mode']=b'Enter Engineer Mode' in console
    d['profile_failed']=b'Load Profile :failed' in console
    d['snapshots']=guest.count(b'=== end snapshot ===')
    d['netstat_lines']=sorted({line.strip() for line in net.splitlines() if line.startswith(('tcp ','udp ','netstat:'))})
    d['host_listen_recorded']=f"127.0.0.1:{d['host_port']}" in ss and f"pid={d['pid']}," in ss
    for i,req in enumerate(d['requests'],1):
        raw=(disk/f'get{i}.http').read_bytes()
        errors=(disk/f'get{i}.stderr').read_bytes()
        assert len(raw)==req['bytes'] and errors.decode('latin1').strip()==req['error']
        assert raw.split(b'\n')[0][:100].decode('latin1').strip()==req['status']
        if raw:
            req['sha256']=hashlib.sha256(raw).hexdigest()
    r['runs'].append(d)
    print(name, d['pid'], start, end, d['host_port'], 'bootinit', d['guest_bootinit'], 'engineer',d['engineer_mode'], 'profile failed',d['profile_failed'], 'ss',d['host_listen_recorded'], 'samples',d['snapshots'], 'QEMU rc',d['qemu_exit'])
    print([q['status'] or q['error'] for q in d['requests']])
    print(*d['netstat_lines'],sep='\n')
(o/'summary.json').write_text(json.dumps(r,indent=2)+'\n')
for filename in ('console.log','guest.log','netstat.txt','host-ss.txt','probes.txt','qemu.log','qemu.cmd','run.json'):
    shutil.copyfile(o/r['primary_run']/filename,o/filename)
