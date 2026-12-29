from pathlib import Path
import csv, hashlib, json, os
from datetime import datetime
out=Path('out')
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def parse(p):
    return json.loads(p.read_bytes())
expected='a7455b914543860feb722b982a7afc510d3857575acace4774b7801cd037e3a3'
assert digest(Path('sample.fw'))==expected
print('sample.fw SHA-256 unchanged',expected)
assert not Path('_work').exists()
print('No _work entry')
assert parse(out/'boot.json')['outcome']=='NoWebDaemon'
assert (out/'boot.log').read_bytes()==(out/'boot.json').read_bytes()
print('boot.json matches original stdout')
assert (out/'layout.txt').read_bytes().count(b'squashfs-root')==2885
print('2885 entries in SquashFS manifest')
rerun=out/'replay-20261228-204034-bJeDUD'
prev=None
for d in [out/t for t in ('native','extended','assisted','network','lan')]+[rerun/'lan']:
    run=parse(d/'run.json')
    start,end=map(datetime.fromisoformat,(run['start'],run['end']))
    assert prev is None or prev<=start
    prev=end
    assert run['qemu_exit']==0 and run['stopped_by_runner']
    assert 'Boot time (phase 1)' in (d/'console.log').read_text(errors='replace')
    for p in run['probes']:
        raw=(d/p['command']).with_suffix('.raw')
        assert raw.stat().st_size==p['bytes']
        assert raw.with_suffix('.stderr').exists()
    print(d,run['start'],run['end'],'PID',run['pid'],'QEMU exit',run['qemu_exit'],'probes',len(run['probes']))
print('No overlapping VM sessions')
for base in [out,rerun]:
    d=base/'lan'
    for name in ['console.log','observer.log','run.json','host-ss.txt','netstat.txt']:
        assert digest(base/name)==digest(d/name)
    assert b'Boot time (phase 2)' in (d/'console.log').read_bytes()
    assert b'anweb -I' in (d/'observer.log').read_bytes()
    assert b'/usr/sbin/anweb' not in (d/'observe.sh').read_bytes()+(d/'init').read_bytes()
    assert (d/'final-80.raw').read_bytes().startswith(b'HTTP/1.1 303')
    assert (d/'wizard-80.raw').read_bytes().startswith(b'HTTP/1.1 200')
    check=parse(base/'wizard-check.json')
    assert check['identical'] and check['file_bytes']==1706
    assert check['file_sha256']==hashlib.sha256((d/'wizard-80.raw').read_bytes().split(b'\r\n\r\n',1)[1]).hexdigest()
    with open(base/'services.tsv') as f:
        rows=list(csv.DictReader(f,delimiter='\t'))
    assert any(r['port']=='80' and r['pid/comm'].endswith('/anweb') for r in rows)
    assert not any(r['port']=='443' for r in rows)
    assert 'sample.fw: OK' in (base/'cleanup.txt').read_text()
    print(base,'phase 2, auto anweb, 303, wizard 200 and body verified, named sockets',sum(r['pid/comm']!='?' for r in rows))
print('OK')
