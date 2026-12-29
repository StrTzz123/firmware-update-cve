"""Keep original serial/curl bytes. Build a summary from run data, separate from the first probe."""
import os,json,hashlib,re,shutil,datetime
from pathlib import Path
out=Path(os.environ['out'])
w=Path(os.environ['w'])
d=out/'boardweb'
for src,dst in [('console.log','console.log'),('observer.log','observer.log'),('host-ss.txt','host-ss.txt'),('netstat.txt','netstat.txt'),('probes-tls.txt','probes.txt'),('probes-tls-login.txt','login-response.txt'),('curl-tls.log','curl.log'),('curl-tls-login.log','curl-login.log'),('curl.log','curl-http80.log'),('probes.txt','http80.txt')]:
    if (d/src).exists():shutil.copyfile(d/src,out/dst)
data=(d/'observer.log').read_bytes()
serial=re.findall(rb'===== snapshot (\w+) =====\r?\n(.*?)===== end \1 =====',data,re.S)
allstats=[]
summary={}
for phase,body in serial:
    m=re.search(rb'=== netstat begin ===\r?\n(.*?)=== netstat end ===',body,re.S)
    if not m:continue
    stats=m.group(1)
    allstats.append(b'===== '+phase+b' =====\n'+body.splitlines()[0]+b'\n'+stats)
    summary[phase.decode()]={'uptime_s':float(body.split()[0]),'listeners':[s.decode().strip() for s in stats.splitlines() if s.startswith((b'tcp',b'udp'))]}
(out/'netstat-all.txt').write_bytes(b''.join(allstats))
runs=sorted((json.loads(p.read_text()) for p in out.glob('*/run.json')),key=lambda m:m['start'])
def parse(t): return datetime.datetime.fromisoformat(t)
assert all(parse(a['end'])<=parse(b['start']) for a,b in zip(runs,runs[1:]))
assert all(m['qemu_returncode']==0 and m['collected'] for m in runs)
assert (out/'boot.json').read_bytes()==(out/'boot.log').read_bytes()
assert hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest()==Path('out/sample.sha256').read_text().split()[0]
result={'original_probe':json.loads((out/'boot.json').read_text()),'sequential':True,'runs':runs,'boardweb_snapshots':summary}
r=runs[-1]
assert r['name']=='boardweb'
for what,key in [('probes.txt','curl-tls'),('login-response.txt','curl-tls-login')]:
    response=(out/what).read_bytes()
    header,body=response.split(b'\r\n\r\n',1)
    assert header.startswith(b'HTTP/1.0 200 OK') and len(response)==r[key]['bytes'] and r[key]['returncode']==0
    info={'total_bytes':len(response),'body_bytes':len(body),'sha256':hashlib.sha256(response).hexdigest()}
    if key=='curl-tls':
        assert b"login.html?error_status=0" in body
    else:
        assert b'<html' in body.lower() and b'</html>' in body.lower()
        info['matches_static_file']=(body==(w/'rootfs/www/login.html').read_bytes())
    result[what]=info
assert b'===== post done =====' in data and any(':443 ' in s for s in summary['post']['listeners'])
assert b'Switch login:' in (out/'console.log').read_bytes()
(out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(summary,indent=2))
print(result['probes.txt'],result['login-response.txt'])
