from pathlib import Path
import json, os, hashlib
o=Path('out')
data=json.loads((o/'summary.json').read_text())
assert (o/'boot.json').read_bytes()==(o/'boot.log').read_bytes()
assert data['probe_tool']['outcome']=='NoWebDaemon'
assert json.loads((o/'boot.exit').read_text())==1
assert hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest()==(o/'sample.sha256').read_text().split()[0]
prev=None
for run in data['runs']:
    d=o/run['mode']
    assert prev is None or prev < run['start_utc']
    prev=run['end_utc']
    assert not any(l.startswith(str(run['pid'])+' ') for l in (d/'after.txt').read_text().splitlines())
    assert run['stop']=='finished'
    assert len(run['probes'])==len(run['guest_times_s'])
    assert b'Run /init as init process' in (d/'console.log').read_bytes()
    assert '127.0.0.1:'+str(run['host_port']) in (d/'host-ss.txt').read_text()
    assert all((d/f'curl-{i+1}.txt').read_bytes() in (d/'probes.txt').read_bytes() for i in range(len(run['probes'])))
    print(run['mode'],run['pid'],run['start_utc'],prev,run['host_port'],len(run['probes']),run['rcS_returned'],run['http_status_lines'],run['guest_endpoints'])
assert not any('/lab_runs/B15-24/_work/' in s for s in (o/'qemu.after.txt').read_text().splitlines())
for f in ('console.log','guest.log','probes.txt','host-ss.txt','netstat.txt','qemu.stderr.log'):
    assert (o/f).read_bytes()==(d/f).read_bytes()
print('sample, harness, run order, per-VM shutdown, probes, serial captures and final copies verified')
