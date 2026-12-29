#!/usr/bin/env python3
"""Offline consistency checks for this B10-03 run (before or after removal of _work)."""
from pathlib import Path
import csv, hashlib, json, re, subprocess, sys
out=Path('out')
ppc=out/'ppc'
sha=hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest()
assert sha=='1c25b33d4e59dfd82cfde2378a2a53018ddc81504277776dfee0ecbc83e33811'
assert json.loads((out/'boot.json').read_text())==json.loads((out/'boot.log').read_text())
assert json.loads((out/'boot.json').read_text())['outcome']=='UnsupportedArch'
layout=(out/'layout.txt').read_text()
assert all(k in layout for k in ['ELF32','big endian','PowerPC','Ant.vxe','VxWorks 6.3','PPC440','vx-main.raw','RFS1 at'])
assert len(re.findall('^component +[0-9]+ header=',layout,re.M))==10
print('Sample SHA-256, layout and helper output verified')
with (ppc/'runs.tsv').open() as f:
    runs=list(csv.DictReader(f,delimiter='\t'))
assert len(runs)==26, len(runs)
for row in runs:
    name=row['case']
    d=ppc/name
    for file in ['cmd.txt','monitor.txt','qmp.jsonl','console.log','serial1.log','trace.log','exit','pid']:
        assert (d/file).is_file(),(name,file)
    assert int(row['qemu_exit'])==(1 if name=='bamboo' else 0)
    if name!='bamboo':
        assert any('QMP' in json.loads(l) for l in (d/'qmp.jsonl').read_text().splitlines())
        assert 'info registers' in (d/'monitor.txt').read_text()
    assert row['uart0_B']==('694' if name=='cold' else '0')
    assert row['uart1_B']=='0'
    assert 'B10-03-'+name+' ' in (d/'cmd.txt').read_text()
print('26 launches accounted for, including the rejected Bamboo 2G configuration')
for case,last in [('observe',75),('observe-lan',36),('observe-step',32)]:
    d=ppc/case
    assert b'fatal kernel task-level exception!' in (d/f'edr-{last}s.bin').read_bytes()
    msg=(d/f'exceptions-{last}s.log').read_bytes()
    assert all(k in msg for k in [b'0x018a69b4',b'0x1fff10b8',b'tRootTask',b'0x019396c8',b'0x1fff11d0'])
    trace=(d/'trace.log').read_bytes()
    assert b'018a69b4 => DSI' in trace
    if (d/'exceptions-8s.log').is_file():
        assert msg==(d/'exceptions-8s.log').read_bytes()
    print(case,'confirmed tRootTask exception,',msg.count(b'data storage'),'records')
lan=ppc/'observe-lan'
for source,target in [('console.log','console.log'),('serial1.log','serial1.log'),('curl.stdout','http.raw'),('curl.stderr','curl.stderr'),('listening.txt','netstat.txt'),('exceptions-36s.log','kernel.log'),('edr-36s.txt','edr.txt')]:
    assert (out/target).read_bytes()==(lan/source).read_bytes()
assert 'curl: (28)' in (out/'curl.stderr').read_text() and (out/'http.raw').stat().st_size==0
assert 'GET / HTTP/1.1' in (out/'curl.stderr').read_text()
assert '127.0.0.1:'+ (lan/'host_port').read_text().strip() in (out/'netstat.txt').read_text()
assert 'pid='+ (lan/'pid').read_text().strip() in (out/'netstat.txt').read_text()
assert (lan/'frames.txt').read_text().count('Request who-has 10.0.2.15')==3
print('Listener PID, loopback, curl exit 28, no HTTP bytes and ARP trace verified')
for file in ppc.glob('*.py'):compile(file.read_bytes(),str(file),'exec')
subprocess.run(['bash','-n','out/commands.sh'],check=True)
print('Shell and Python syntax OK')
if '--clean' in sys.argv:
    assert not Path('_work').exists()
    assert 'B10-03=0' in (out/'cleanup.txt').read_text()
    print('Scratch cleanup and pgrep report OK')
