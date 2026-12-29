from pathlib import Path
import hashlib, json, os
O=Path(os.environ['O'])
W=Path(os.environ['W'])
first=json.loads((O/'boot.json').read_bytes())
print('Harness:',first.get('outcome'),first.get('host_port'),first.get('readiness',{}).get('http_status'))
R=json.loads((O/'web/result.json').read_bytes())
assert not R['remaining']
console=(O/'web/console.log').read_bytes()
net=(O/'web/netstat.txt').read_bytes()
assert b'@@END-FINAL@@' in console and b'@@READY@@' in console
assert net in console.replace(b'\r',b'') and b'/lighttpd' in net and b'/upgrade' in net
assert b'/sbin/getty' in (O/'web/final.log').read_bytes()
print('Serial final snapshot, netstat, init/getty and QEMU exit recorded.')
assert len(R['requests'])==5
for r in R['requests']:
    data=(O/'web'/r['file']).read_bytes()
    head,body=data.split(b'\r\n\r\n',1)
    assert r['rc']==0 and head.startswith(b'HTTP/1.1 200 OK')
    f='css/bootstrap.css' if r['file']=='css.txt' else 'protected.html'
    assert body==(W/'customer/www'/f).read_bytes()
    assert hashlib.sha256(body).hexdigest()==r['sha256_body']
    print(r['file'],r['status'],len(body),'bytes',f,'byte match',r['sha256_body'])
for f in ['console.log','dmesg.log','netstat.txt','probes.txt','probes.stderr','https.txt','https.stderr','host-ss.txt','result.json']:
    assert (O/f).read_bytes()==(O/'web'/f).read_bytes()
print('Top-level log copies match web/ exactly.')
