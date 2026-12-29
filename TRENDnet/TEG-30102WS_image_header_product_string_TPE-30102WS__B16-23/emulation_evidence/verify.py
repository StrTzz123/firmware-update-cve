"""Validate this run from its saved evidence, also usable after removing _work/."""
import hashlib,json,re
from pathlib import Path
O=Path(__file__).resolve().parent
D=O.parent
def sha(b):
    return hashlib.sha256(b).hexdigest()
def check(name,test):
    print('PASS' if test else 'FAIL',name,flush=True)
    if not test: raise SystemExit(1)
check('sample.fw',sha((D/'sample.fw').read_bytes())==(O/'sample.sha256').read_text().split()[0]=='34668b843c5dccc90f3f8b4901616583ca648ad034b15d6577945045ef06a598')
check('five SquashFS layers',len(re.findall('^source offset ',(O/'layout.txt').read_text(),re.M))==5)
check('probe early return and exact JSON copy',(O/'boot.log').read_bytes()==(O/'boot.json').read_bytes() and json.loads((O/'boot.json').read_text())['outcome']=='NoWebDaemon' and (O/'boot.exit').read_text().strip()=='1')
a=(O/'console-loader.log').read_bytes()
s=(O/'console.log').read_bytes()
check('stage 1 flash/UIO failure captured',all(x in a for x in (b'Stage 1 booted',b'/proc/mtd',b'vcfw_uio',b'Kernel panic')))
check('init, rcS, switch and serial login',all(x in s for x in (b'rcS returned',b'switch_app rc=1',b'Mtd open(conf) fails',b'vcoreiii login:')))
check('dmesg extraction',len((O/'dmesg.log').read_bytes())>1000 and (O/'dmesg.log').read_bytes() in s)
net=(O/'netstat.txt').read_bytes()
for stage in ['rcS','switch','default','custom']:
    b=stage.encode()
    part=net.split(b'=== B16: NETSTAT '+b+b' ===')[1].split(b'=== B16: END NETSTAT')[0]
    check('guest sockets '+stage,part in s and b'0.0.0.0:22 ' in part and b'0.0.0.0:123 ' in part and ((b'0.0.0.0:80 ' in part)==(stage in ('default','custom'))))
r=json.loads((O/'run.json').read_text())
check('three HTTP phases and ten GET requests',r['complete'] and len(r['probes'])==10 and r['stages']==['switch','default','custom'])
check('host loopback forward',('127.0.0.1:'+str(r['host_port'])) in (O/'host-ss.txt').read_text())
combined=(O/'probes.txt').read_bytes()
for p in r['probes']:
    n=p['stage']+'-'+(p['path'][1:] or 'root')
    raw=(O/'http'/(n+'.http')).read_bytes()
    t=(O/'http'/(n+'.trace')).read_bytes()
    ok=(t+raw in combined and len(raw)==p['response_bytes'] and ('GET '+p['path']+' HTTP/1.1').encode() in t)
    if p['stage']=='switch':
        ok=ok and not raw and p['rc']==56 and b'Connection reset by peer' in t
    else:
        h,_,body=raw.partition(b'\r\n\r\n')
        ok=ok and h.startswith(b'HTTP/1.1 200 OK') and p['rc']==0 and p['matches'] and p['source_sha256']==p['body_sha256']==sha(body)
        if (D/'_work/rootfs').is_dir():
            ok=ok and body==(D/'_work/rootfs'/p['source']).read_bytes()
    check(n,ok)
