#!/usr/bin/env python3
"""Read saved logs, retaining the original console and curl byte streams."""
from pathlib import Path
import sys,json,re
base=Path(sys.argv[1])
runs=[]
assert (base/'boot.log').read_bytes()==(base/'boot.json').read_bytes()
for stage in ['01-early','.', '02-middleware','03-sensor','04-profile','05-driver-logs']:
    folder=base/stage
    m=json.loads((folder/'run.json').read_text())
    m['folder']=stage
    console=(folder/'console.log').read_bytes()
    assert m['serial_bytes']==len(console)
    assert not runs or m['start_utc']>=runs[-1]['stop_utc']
    if m['observer_finished']:
        assert b'=== B04 READY ===' in console
    raw=(folder/'netstat.txt').read_bytes()
    m['sockets']={}
    for label,body in re.findall(br'=== B04 NET (\w+) ===(.*?)=== B04 END \1 ===',raw,re.S):
        m['sockets'][label.decode()]=[s.strip().decode('utf8','replace') for s in body.splitlines() if s.startswith((b'tcp ',b'udp ',b'tcp6 ',b'udp6 '))]
    m['observed_ipv4']=sorted(set(a.decode() for a in re.findall(br'inet addr:([0-9.]+)',console)))
    for test in m['curl']:
        stem=test['tag']+'-'+test['scheme']
        out=(folder/(stem+'.stdout')).read_bytes()
        err=(folder/(stem+'.stderr')).read_bytes()
        assert len(out)==test['stdout_bytes'] and err in (folder/'probes.txt').read_bytes()
        test['status']=next((line.decode('latin1') for line in out.splitlines() if line.startswith(b'HTTP/')),None)
    runs.append(m)
result={'probe_tool':json.loads((base/'boot.json').read_text()),'vendor_kernel':(base/'vendor.status').read_text().splitlines()[0],'arm_virt':runs}
(base/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
for m in runs:
    print(m['folder'],m['pid'],m['start_utc'],m['stop_utc'],m['observer_finished'],list(m['sockets']),m['observed_ipv4'],m['guest_to_localhost'],[r['exit'] for r in m['curl']])
