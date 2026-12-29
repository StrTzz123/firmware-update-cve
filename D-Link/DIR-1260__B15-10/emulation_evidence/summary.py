"""Index a finished run, preserving the original output bytes in per-probe files."""
import ipaddress, json, hashlib, re, shutil, sys
from pathlib import Path
out=Path(__file__).resolve().parent
tag=sys.argv[1]
d=out/tag
data=json.loads((d/'run.json').read_text())
assert data['end'] and data['qemu_exit'] is not None
for file in ['console.log','observer.log','netstat.txt','host-ss.txt','run.json']:
    if (d/file).exists():
        shutil.copyfile(d/file,out/file)
log=(d/'observer.log').read_text(errors='replace')
records=log.split('[B15] snapshot 3\n')[-1].split('[B15] syslog')[0]
net=None
owners={}
rows=[]
for line in records.splitlines():
    m=re.fullmatch(r'/proc/(\d+) (.+)',line)
    if m: owner=m[1]+'/'+m[2]
    sock=re.search(r' -> socket:\[(\d+)\]',line)
    if sock: owners.setdefault(sock[1],set()).add(owner)
    if line.startswith('/proc/net/'): net=line[10:]
    if net in ('tcp','tcp6','udp','udp6') and re.match(r'^\s*\d+: ',line):
        fields=line.split()
        if fields[3]!=('0A' if net.startswith('tcp') else '07'): continue
        address,hexport=fields[1].split(':')
        raw=bytes.fromhex(address)
        ip=ipaddress.ip_address(b''.join(raw[n:n+4][::-1] for n in range(0,len(raw),4)))
        inode=fields[9]
        rows.append((net,int(hexport,16),str(ip),inode,','.join(sorted(owners.get(inode,{'?'})))))
with open(out/'services.tsv','w') as f:
    print('protocol','port','local_address','inode','pid/comm',sep='\t',file=f)
    for r in sorted(rows): print(*r,sep='\t',file=f)
with open(out/'probes.txt','wb') as f:
    for p in data['probes']:
        prefix=p['command'][:-4]
        f.write(f"\n##### {tag}/{prefix}  {p['start']}  exit={p['curl_exit']} #####\n".encode())
        for ext in ('cmd','stderr','raw'):
            name=prefix+'.'+ext
            b=(d/name).read_bytes()
            if ext=='raw': assert len(b)==p['bytes']
            f.write(f"\n--- {name} ({len(b)} bytes) ---\n".encode()+b)
wizard=d/'wizard-80.raw'
if wizard.is_file():
    raw=wizard.read_bytes()
    body=raw.partition(b'\r\n\r\n')[2]
    fw=Path('_work/rootfs/srv/anweb/apps/wizard/index-wizard.html').read_bytes()
    digest=lambda x: hashlib.sha256(x).hexdigest()
    (out/'wizard-check.json').write_text(json.dumps(dict(response_body_bytes=len(body),
        response_sha256=digest(body),guest_file='/srv/anweb/apps/wizard/index-wizard.html',
        file_bytes=len(fw),file_sha256=digest(fw),identical=body==fw),indent=2)+'\n')
