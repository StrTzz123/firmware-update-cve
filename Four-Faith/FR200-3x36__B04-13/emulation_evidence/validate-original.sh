#!/usr/bin/env bash
set -euo pipefail
umask 077
cd ~/lab_runs/B04-13
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
P=$HOME/.conda/envs/iotverify/bin/python
for script in out/*.sh out/*/*.sh; do bash -n "$script"; done
sha256sum -c out/sample.sha256
"$P" - <<'PY'
import json,hashlib,sys,re
from pathlib import Path
o=Path('out')
for n in ['.','recheck']:
 d=o/n
 j=json.loads((d/'boot.json').read_bytes())
 assert j==json.loads((d/'boot.log').read_bytes())
 assert j['outcome']=='ReachOK' and j['readiness']['http_status']==200 and j['probes'][0]['resp_bytes']==1818
 assert '127.0.0.1:'+str(j['host_port'])+'-192.168.0.1:80' in (d/'boot.qemu.txt').read_text()
 print('probe',n,j['outcome'],j['host_port'],j['readiness']['body_bytes'])
for a,b in [('console.log','boot.console.log'),('netstat.txt','netstat.txt'),('probes.txt','probes.txt'),('interfaces.txt','interfaces.txt'),('ss.txt','ss.txt')]:
 assert (o/a).read_bytes()==(o/'recheck'/b).read_bytes()
assert len((o/'probes.txt').read_bytes().split(b'\r\n\r\n',1)[1])==1474
assert '0.0.0.0:80 ' in (o/'netstat.txt').read_text()
assert '127.0.0.1:50941' in (o/'ss.txt').read_text()
for d in sorted(o.iterdir()):
 if not d.is_dir() or not (d/'result.json').exists():continue
 j=json.loads((d/'result.json').read_bytes())
 assert j['qemu_exit']==0 and j['ss'] and not j['exited_on_own']
 assert '/proc/1/exe -> /sbin/init' in (d/'console.log').read_text(errors='replace')
 assert 'B04-13/_work/' not in (d/'qemu.after.txt').read_text()
 for pre,probe in zip(('first-',''),j['probes']):
  assert (d/(pre+'probes.txt')).stat().st_size==probe['response_bytes']
  assert (d/(pre+'curl.stderr')).stat().st_size>0
 print(d.name,'PID',j['pid'],'reaped, curl', [a['exit'] for a in j['probes']])
for p in o.rglob('*.py'):compile(p.read_bytes(),str(p),'exec')
print('Python syntax, JSON, raw body length, host port, logs, and QEMU exit checks passed')
PY
