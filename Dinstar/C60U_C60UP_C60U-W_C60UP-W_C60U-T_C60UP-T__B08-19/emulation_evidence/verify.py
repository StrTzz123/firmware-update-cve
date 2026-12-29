"""Cross-check the saved GET / body and correlate listener inodes with guest processes."""
from pathlib import Path
import hashlib, ipaddress, json, re, sys
def digest(b):
    return hashlib.sha256(b).hexdigest()
root=Path('_work/rootfs/app/resources/www/htdocs')
page=(root/'index.html').read_bytes()
def check(d):
    meta=json.loads((d/'run.json').read_text())
    guest=(d/'guest.log').read_bytes()
    print('mode',d.name, 'pid',meta['pid'],meta['start'],meta.get('end'),meta.get('stop_reason'))
    print('firmware /app/resources/www/htdocs/index.html', len(page),digest(page))
    for kind in ('rootfs','jffs2'):
        js=Path('_work',kind,'app/resources/www/htdocs/js/common.js').read_bytes()
        print(kind,'common.js',digest(js))
    for result in meta['probes']:
        scheme=result['url'].split(':')[0]
        path=d/(result['tag']+'-'+scheme+'.response')
        response=path.read_bytes()
        body=response.partition(b'\r\n\r\n')[2]
        print(path.name,result['url'],'curl exit',result['rc'],'status',repr(result['status']),'total bytes',len(response))
        if body:
            print('body',len(body),digest(body),'identical to index.html:',body==page)
    local=re.search(rb'=== GUEST LOOPBACK GET / ===.*?=== END GUEST LOOPBACK ===',guest,re.S)
    if local:
        (d/'guest-loopback.txt').write_bytes(local[0]+b'\n')
        print('loopback contains HTTP 200 and exact index.html:',b'200 OK' in local[0] and page in local[0])
    print('--- Mapping from /proc/net, /proc/<pid>/fd and ps (same snapshot) ---')
    for tag,raw in re.findall(rb'=== SNAP (\w+) ===(.*?)=== ENDSNAP \1 ===',guest,re.S):
        snap=raw.decode('utf-8','replace')
        print(tag.decode(),snap.splitlines()[1])
        owners={}
        for pid,ino in re.findall(r'/proc/(\d+)/fd/.*?socket:\[(\d+)\]',snap):
            cmd=re.search(r'^\s*'+pid+r'\s+\S+\s+\d+\s+\S+\s+(.+)$',snap,re.M)
            owners.setdefault(ino,[]).append(pid+' '+(cmd[1] if cmd else '?'))
        proto=None
        for line in snap.splitlines():
            if line.startswith('--- /proc/net/'):
                proto=line.split('/')[-1]
            elif proto and re.match(r'\s*\d+: [0-9A-F]+:',line):
                fields=line.split()
                if fields[3] != ('0A' if proto.startswith('tcp') else '07'): continue
                addr,port=fields[1].split(':')
                ip=ipaddress.ip_address(b''.join(bytes.fromhex(addr[i:i+8])[::-1] for i in range(0,len(addr),8)))
                ino=fields[9]
                print(proto,ip,int(port,16),'inode',ino,'|','; '.join(owners.get(ino,['?'])))
for mode in sys.argv[1:]:
    d=Path('out')/mode
    with (d/'verification.txt').open('w') as f:
        import contextlib
        with contextlib.redirect_stdout(f): check(d)
