"""Read-only consistency checks for a completed B09-29 lab-web run."""
from pathlib import Path
import json,hashlib,sys,re,subprocess
base=Path.home()/'lab_runs/B09-29'
out=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else base/'out'
lab=out/'lab-web'
result=json.loads((out/'qemu.json').read_text())
console=(out/'console.log').read_bytes()
observed=(out/'observer.log').read_bytes().replace(b'\r',b'')
netstat=(out/'netstat.txt').read_bytes()
def check(test,msg):
    print(('OK   ' if test else 'FAIL ')+msg)
    if not test: issues.append(msg)
issues=[]
check(hashlib.sha256((base/'sample.fw').read_bytes()).hexdigest()==(out/'sample.sha256').read_text().split()[0]==(base/'out/verify/sample.sha256').read_text().split()[0],'sample SHA-256 unchanged')
check(not (base/'_work').exists() and not (base/'out/verify/_work').exists(),'temporary trees removed')
procs=subprocess.run(['pgrep','-a','qemu-system'],capture_output=True)
check(procs.returncode in (0,1) and b'B09-29' not in procs.stdout,'no B09-29 QEMU in pgrep -a qemu-system')
check(b"UCI package name 'cfg.yaml'" in (out/'boot.log').read_bytes() and json.loads((out/'boot.json').read_text())['exit']==1,'helper failure captured')
check(b'VFS: Mounted root (ext2' in console and result['partitions']==[1,2,3,4] and b'INITING WEBSPP OK' in console,'guest ext2, four ext4 mounts, vendor web startup')
check(b'unable to initialize hardware' in observed and b'failed to open board-driver' in console,'board failure preserved')
check(result['netstat_snapshots']==8 and all(re.search(rb':'+p+rb'\s.*LISTEN\s+\d+/'+name,netstat) for p,name in [(b'80',b'webspp'),(b'443',b'webspp'),(b'22',b'sshd'),(b'23',b'telnetd')]),'guest socket snapshots')
check(result['lab_rule_active'] and result['lab_rules_removed'],'temporary HTTP rules added and removed inside guest')
check([i['rc'] for i in result['probes']]==[28,0,0,0,28],'host-side curl timeouts surround three successful requests')
check(all((lab/f'curl-{i}.http').read_bytes().startswith(b'HTTP/1.0 302 Redirect\r\n') for i in (5,6)) and b'Location: http://192.168.1.2/login\r\n' in (out/'probes.txt').read_bytes(),'redirect to login')
check((out/'login.http').read_bytes().startswith(b'HTTP/1.0 200 OK\r\n') and b'<title>Login</title>' in (out/'login.http').read_bytes(),'login page received')
check(len(result['guest'])==4 and set(result['guest'].values())=={'HTTP/1.0 302 Redirect'},'four guest-local GETs')
check(all((out/a).read_bytes()==(lab/b).read_bytes() for a,b in [('probes.txt','curl-5.http'),('login.http','curl-login.http'),('console.log','console.log'),('netstat.txt','netstat-8.txt'),('guest-http.txt','guest-7.http')]),'top-level log copies are byte-identical')
check(f'127.0.0.1:{result["host_port"]}'.encode() in (out/'ss-host.txt').read_bytes() and result['exit']==0 and f'reaped {result["pid"]} 0' in (out/'lab-web.log').read_text(),'loopback listener and clean process exit')
sys.exit(int(bool(issues)))
