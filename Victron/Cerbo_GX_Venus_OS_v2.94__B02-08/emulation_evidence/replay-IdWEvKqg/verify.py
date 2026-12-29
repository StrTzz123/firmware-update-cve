"""Validate the final run against the unmodified unpacked rootfs. Keep original streams untouched."""
from pathlib import Path
import os, json, re, hashlib, shutil
O=Path(os.environ['O'])
W=Path(os.environ['W'])
D=O/'native'
for name in ('console.log','guest.log','netstat.txt','probes.txt','ss-host.txt','ss-after.txt','result.json'):
    shutil.copyfile(D/name,O/name)
r=json.loads((D/'result.json').read_text())
g=(D/'guest.log').read_bytes()
c=(D/'console.log').read_bytes()
for name,begin,end in (('socket-owners.txt',b'=== SOCKET OWNERS ===',b'=== END SOCKET OWNERS ==='),
                       ('versions.txt',b'=== VERSION FILE ===',b'=== END VERSION FILE ===')):
    sections=[a.split(end)[0].lstrip(b'\r\n') for a in g.split(begin)[1:] if end in a]
    if sections: (O/name).write_bytes(sections[-1])
checks={}
def ck(label,result):
    checks[label]=bool(result)
    print('OK' if result else 'CHECK',label)
ck('NoWebDaemon early exit preserved',json.loads((O/'boot.json').read_text()).get('outcome')=='NoWebDaemon')
ck('both slot images compared equal before boot',(O/'final-card.log').read_text().count('cmp OK:')==2)
for s in [b'Linux version 5.10.109-venus-8',b'Run /sbin/init as init process',b'Entering runlevel: 5',
          b'data partition is fine',b'Active version: 20230412212730 v2.94',b'Backup version: 20230412212730 v2.94',
          b'LAB: /data/rc.local reached',b'RTC enabled']:
    ck(s.decode(),s in c)
ck('guest netstat has 80/tcp',b'0.0.0.0:80 ' in (D/'netstat.txt').read_bytes())
ck('forward bound only on IPv4 loopback',f"127.0.0.1:{r['host_port']}" in (D/'ss-host.txt').read_text() and str(r['pid']) in (D/'ss-host.txt').read_text())
ck('forward absent after exit','LISTEN' not in (D/'ss-after.txt').read_text())
ck('QEMU exited cleanly',r['qemu_exit']==0)
for req in r['requests']:
    raw=(D/req['file']).read_bytes()
    ck(req['file']+' captured size',len(raw)==req['bytes'])
    head,_,body=raw.partition(b'\r\n\r\n')
    print(req['file'],req['status'],'payload bytes',len(body),'SHA-256',hashlib.sha256(body).hexdigest())
    if req['file']=='root-final.http':
        ck('GET / after rc.local', req['rc']==0 and head.startswith(b'HTTP/1.1 200 OK') and b'<title>Remote Console on LAN</title>' in body and b'X-Powered-By: PHP/' in head)
    if req['path']=='/app/':
        ck('GET /app/ body byte-identical to firmware index.html',req['rc']==0 and head.startswith(b'HTTP/1.1 200 OK') and body==(W/'rootfs/var/www/venus/default/app/index.html').read_bytes())
ck('both web paths and late confirmation captured',any(x['path']=='/app/' for x in r['requests']) and any(x['file']=='root-final.http' for x in r['requests']))
print('Passed',sum(checks.values()),'of',len(checks))
if not all(checks.values()): raise SystemExit(1)
