"""Cross-check the collected outputs. No live target or host probes."""
import hashlib, json, re, csv
from pathlib import Path
p=Path(__file__).resolve().parent
d=p/'final'
run=json.loads((p/'run.json').read_text())
seen=run['observed']
checks=[]
def add(label,ok):
    checks.append(bool(ok))
    print(('OK   ' if ok else 'CHECK'),label)
add('sample unchanged',hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest()==run['sample_sha256']=='2f174977c5420b4f2a7c5792f8976fc273e5f841c5d2155c0824a9b1e45c4835')
add('probe early-return JSON equals raw stdout',json.loads((p/'boot.log').read_text())==json.loads((p/'boot.json').read_text()))
rows=list(csv.DictReader((p/'runs.tsv').open(),delimiter='\t'))
add('all observed QEMU PIDs exited cleanly', all(x['qemu_exit']=='0' for x in rows))
add('no overlapping guest runs',all(a['utc_finish']<=b['utc_start'] for a,b in zip(rows,rows[1:])))
add('trace file sizes match stderr byte counts',all(a['trace_bytes']==a['trace_stored'] for a in rows))
for f,g in [('console.log','usart0.log'),('host-ss.txt','netstat.txt'),('probes.txt','probes.txt'),('home.txt','home.txt'),('guestnet.txt','guestnet.txt')]:
    add('exact copy of '+g,(p/f).read_bytes()==(d/g).read_bytes())
for part in ('interfaces.txt','netstat.txt'):
    add('raw serial excerpt '+part,(p/part).read_bytes() in (d/'usart0.log').read_bytes())
n=(p/'netstat.txt').read_text(errors='replace')
tcp=sorted(set(map(int,re.findall(r'TCP\s+\d+\s+\d+\s+[\d.]+\.(\d+)\s+\S+\s+LISTEN',n))))
udp=sorted(set(map(int,re.findall(r'UDP\s+\d+\s+\d+\s+[\d.]+\.(\d+)\s+',n))))
print('inetstatShow TCP',tcp,'UDP',udp)
add('TCP LISTEN matches later read-only snapshot',tcp==seen['tcp_listen'])
add('UDP bindings match later read-only snapshot',udp==seen['udp_bound'])
add('ss belongs to the QEMU PID and loopback port', all(s in (p/'host-ss.txt').read_text() for s in ['pid='+str(run['qemu']['pid'])+',','127.0.0.1:'+str(seen['host_loopback_port'])+' ']))
add('console not truncated',int(re.search(r'irq6=\d+ tx=(\d+)',(d/'board.log').read_text())[1])==(d/'usart0.log').stat().st_size)
add('one main and two DUC completions',seen['fpga_config_messages']==3)
add('guest HTTP redirect confirmed',seen['http'][0]['status']=='HTTP/1.0 302 Redirect' and seen['http'][0]['Location']=='http://192.168.1.101/home.asp')
print('checks passed',sum(checks),'/',len(checks))
