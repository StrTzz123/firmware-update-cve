"""Confirm the HTTP artifacts directly against the extracted sample. Map local guest socket inodes to recorded owners."""
from pathlib import Path
from collections import defaultdict
import os,re,json,hashlib,socket
d=Path(os.environ['O'])
w=Path(os.environ['W'])
j=json.loads((d/'run.json').read_text())
assert j['reason']=='observed' and j['exit_code']==0
print('Final guest PID',j['pid'],'host tcp',j['host_port'])
print('Console snapshots', (d/'console.log').read_bytes().count(b'---BEGIN netstat---'))
assert (d/'netstat.2.txt').read_bytes()==(d/'netstat.3.txt').read_bytes()
print('Last two netstat snapshots match')
for part in ('netstat','ps','mounts','ifconfig','net-tcp','net-udp','sockets','messages'):
    assert (d/(part+'.txt')).read_bytes()==(d/(part+'.3.txt')).read_bytes()
    assert (d/(part+'.txt')).read_bytes() in (d/'console.log').read_bytes()
owners=defaultdict(set)
for name in (d/'sockets.txt').read_text().splitlines():
    m=re.fullmatch(r'/proc/(\d+)/fd/\d+ (\S+) socket:\[(\d+)\]',name)
    if m:
        pid,comm,ino=m.groups(); owners[ino].add(f'{comm}({pid})')
for proto,state in [('tcp','0A'),('udp','07')]:
    for row in (d/f'net-{proto}.txt').read_text().splitlines()[1:]:
        f=row.split()
        if len(f)<10 or f[3]!=state: continue
        ip,port=f[1].split(':');ino=f[9]
        print(proto,socket.inet_ntoa(bytes.fromhex(ip)[::-1]),int(port,16),'inode',ino,','.join(sorted(owners[ino])) or '?')
full=b''
for res in j['http']['results']:
    name=res['path'][1:] or 'index.html'
    raw=(d/(name+'.http')).read_bytes(); full+=raw
    hdr,body=raw.split(b'\r\n\r\n',1)
    assert res['curl_rc']==0 and hdr.startswith(b'HTTP/1.0 200 OK')
    assert len(raw)==res['response_bytes'] and len(body)==res['body_bytes']
    assert body==(w/'rootfs/var/www'/name).read_bytes()
    assert hashlib.sha256(body).hexdigest()==res['sha256']
    print('HTTP 200',res['path'],len(body),'bytes verified')
assert len(j['http']['results'])==5 and full==(d/'probes.txt').read_bytes()
print('Concatenated responses',len(full),'bytes verified')
