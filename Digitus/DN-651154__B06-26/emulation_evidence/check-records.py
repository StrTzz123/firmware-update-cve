"""Verify these two recorded sets without booting or needing _work."""
from pathlib import Path
import json,hashlib,datetime,subprocess
o=Path(__file__).resolve().parent
replay=o/'replay-JmHciN4O'
allruns=[]
for path in [o,replay]:
    print('Record', path.name)
    x=json.loads((path/'summary.json').read_text())
    assert (path/'boot.log').read_bytes()==(path/'boot.json').read_bytes()
    assert x['original_probe']['outcome']=='NoWebDaemon'
    assert (path/'cleanup.txt').read_text().endswith('_work removed\n')
    assert 'B06-26 QEMU processes: 0' in (path/'cleanup.txt').read_text()
    assert len((path/'cpio-list.txt').read_text().splitlines())==712
    for r in x['runs']:
        d=path/r['name']
        assert r==json.loads((d/'run.json').read_text())
        assert r['collected'] and r['qemu_returncode']==0
        allruns.append(r)
        print(r['name'],r['pid'],r['start'],r['end'],'QEMU rc=0')
    for dst,src in [('probes.txt','probes-tls.txt'),('login-response.txt','probes-tls-login.txt'),('netstat.txt','netstat.txt'),('console.log','console.log'),('observer.log','observer.log'),('host-ss.txt','host-ss.txt'),('http80.txt','probes.txt'),('curl-http80.log','curl.log')]:
        assert (path/dst).read_bytes()==(path/'boardweb'/src).read_bytes()
    for filename in ['probes.txt','login-response.txt']:
        raw=(path/filename).read_bytes()
        assert raw.startswith(b'HTTP/1.0 200 OK') and hashlib.sha256(raw).hexdigest()==x[filename]['sha256']
    assert 'SSL certificate verified via OpenSSL.' in (path/'curl.log').read_text()
    assert 'SSL certificate verified via OpenSSL.' in (path/'curl-login.log').read_text()
    assert b'Connection reset by peer' in (path/'curl-http80.log').read_bytes()
for f in ('probes.txt','login-response.txt'):
    a,b=[(p/f).read_bytes().split(b'\r\n\r\n',1)[1] for p in (o,replay)]
    print(f,'body bytes',len(a),len(b),'identical',a==b,'body SHA256',hashlib.sha256(a).hexdigest(),hashlib.sha256(b).hexdigest())
assert len(allruns)==8
t=datetime.datetime.fromisoformat
assert all(t(a['end'])<=t(b['start']) for a,b in zip(allruns,allruns[1:]))
print('8 non-overlapping VM lifetimes, serial logs and responses verified')
assert not (o.parent/'_work').exists()
result=subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
assert result.returncode in (0,1)
mine=[s for s in result.stdout.splitlines() if ' -name B06-26-' in s or '/lab_runs/B06-26/' in s]
assert not mine
print('pgrep -a qemu-system | B06-26 count',len(mine),'(unrelated command lines omitted)')
