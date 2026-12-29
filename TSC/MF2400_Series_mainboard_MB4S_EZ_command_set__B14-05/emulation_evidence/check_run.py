"""Verify the two recorded boots and produce the timeline of this session."""
import re, subprocess, json
from pathlib import Path
from datetime import datetime, timezone
out=Path('out')
repeat=out/'replay_20261228T120936Z_488464'
print('UTC',datetime.now(timezone.utc).isoformat())
subprocess.run(['sha256sum','-c','out/sample.sha256'],check=True)
assert not Path('_work').exists()
print('_work absent')
runs=[]
for d in [f.parent for f in out.glob('*/status.txt')]+[repeat/'lan']:
    raw=(d/'run.log').read_text()
    p,t=re.search(r'^pid (\d+) (\S+)',raw,re.M).groups()
    rc,end=re.search(r'^exit (\d+) (\S+)',raw,re.M).groups()
    assert int(rc)==0
    assert 'pid='+p+' exit=0' in (d/'status.txt').read_text()
    runs.append((t,end,str(d.relative_to(out)),p,rc,str((d/'console.log').stat().st_size)))
runs.sort()
assert all(x[1]<=y[0] for x,y in zip(runs,runs[1:]))
(out/'runs.tsv').write_text('start_utc\tend_utc\tstage\tpid\texit\tserial_bytes\n'+''.join('\t'.join(row)+'\n' for row in runs))
print('QEMU runs recorded',len(runs),'overlaps=0')
ps=subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
assert ps.returncode in (0,1)
ourpids={r[3] for r in runs}
print('pgrep -a qemu-system (only PID and executable shown for unrelated jobs)')
for line in ps.stdout.splitlines():
    pid,exe,*args=line.split()
    print(pid,exe)
    assert pid not in ourpids and '_work/unpacked/MB4S.bin' not in line
print('No live QEMU from these runs')
probe=(out/'probes.txt').read_bytes()
assert probe==(out/'lan/curl1.out').read_bytes()
assert (out/'netstat.txt').read_bytes()==(out/'lan/ss.txt').read_bytes()
assert (out/'qemu.log').read_bytes()==(out/'lan/qemu.log').read_bytes()
assert (out/'boot.log').read_bytes()==(out/'boot.json').read_bytes()
assert (repeat/'lan/curl1.out').read_bytes()==(repeat/'lan/curl2.out').read_bytes()==probe
for base,num in [(out,1),(repeat,2)]:
    r=json.loads((base/'system_boot.json').read_text())
    assert r['outcome']=='HTTP root verified' and r['tx_response_count']==num
    assert len(r['probes'])==num and all(i['matches_guest_tx'] for i in r['probes'])
    port=r['host_port']
    ss=subprocess.run(['ss','-H','-lntp','sport','=',str(port)],capture_output=True,text=True,check=True)
    print('TCP',port,'rows after QEMU exit',len(ss.stdout.splitlines()))
    assert not any(('pid='+p+',') in ss.stdout for p in ourpids)
    print(base,num,'response(s) match QTest transmit bytes')
pcap=(repeat/'lan/wire.pcap').read_bytes()
assert pcap.count(probe)==2 and pcap.count(b'GET / HTTP/1.1\r\n')==2
print('QEMU pcap verifies two GET / requests and two byte-identical HTTP responses')
print('All checks passed')
