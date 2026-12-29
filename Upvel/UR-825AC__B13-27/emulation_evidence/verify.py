#!/usr/bin/env python3
"""Cross-check observed HTTP, serial, process and forwarding evidence."""
import hashlib, json, re, sys
from pathlib import Path
o=Path(__file__).resolve().parent
def get(n):return (o/n).read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
h=json.loads(get('boot.json'))
print('Harness:',h.get('outcome'),h.get('host_port'),h.get('readiness',{}).get('reason'))
con=get('console.log')
net=get('netstat.txt')
assert net in con
print('Serial excerpt identical:',len(net),'bytes')
for marker in [b'=== LAB: exec /bin/init ===',b'=== LAB: vendor rcS returned ===',b'process 1/init /bin/busybox',b'UR-825AC login:']:
    assert marker in con,marker
    print('Found',marker.decode())
assert re.search(rb'TCP_LISTEN tcp 0\.0\.0\.0:80 .*owner=\d+/boa',net)
for row in net.decode(errors='replace').splitlines():
    if row.startswith(('TCP_LISTEN','UDP_SOCKET')):print(row)
port=re.search(rb'127\.0\.0\.1:([0-9]+)-192\.168\.0\.1:80',get('malta-argv.txt')).group(1)
assert b'127.0.0.1:'+port in get('host-ss.txt')
assert b'LISTEN' not in get('ss-after.txt')
print('Host port',port.decode(),'listening during test, closed afterwards')
for name,path,html in [('probes','/','index.html'),('index-htm','/index.htm','index.htm')]:
    head,body=get(name+'.txt').split(b'\r\n\r\n',1)
    assert head.startswith(b'HTTP/1.1 200 OK') and b'Boa/0.94.14rc21' in head
    assert b'> GET '+path.encode()+b' HTTP/1.1' in get(name+'.stderr')
    assert len(body)==int(re.search(br'Content-Length: (\d+)',head).group(1))
    if path=='/':
        assert (sha(body)+'  web/index.html').encode() in get('platform.txt')
        if len(sys.argv)>1: assert body==(Path(sys.argv[1])/'web'/html).read_bytes()
    else:
        assert b'<title>Upvel UR-825AC Router</title>' in body
    print(path,head.splitlines()[0].decode(),'body',len(body),'sha256',sha(body))
print('GET / body SHA-256 matches web/index.html. Both content lengths verified.')
print('Module version errors:',con.count(b'invalid module format'))
