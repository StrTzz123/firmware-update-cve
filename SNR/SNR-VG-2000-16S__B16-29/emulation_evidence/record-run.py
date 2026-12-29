from pathlib import Path
import json,sys,shutil,os
out=Path(os.environ['LAB'])/'out'
names=sys.argv[1:]
results=[]
for name in names:
    path=out/name
    raw=json.loads((path/'run.json').read_text())
    netstat=path/'netstat.txt'
    sockrows=[]
    if netstat.is_file():
        sockrows=[x for x in netstat.read_text(errors='replace').splitlines() if x.startswith(('tcp','udp'))]
    valid=netstat.exists() and b'Active Internet' in netstat.read_bytes()
    results.append({'name':name,**{k:raw.get(k) for k in ('start','end','pid','exit','host_port','guest','curl_exit','response_bytes','login_exit','login_bytes','recheck_at','recheck_exit','recheck_bytes')},'netstat':sockrows if valid else None})
print(json.dumps(results,indent=2))
(out/'runs.json').write_text(json.dumps(results,indent=2)+'\n')
best=out/names[-1]
for fn in ('console.log','netstat.txt','netstat-last.txt','host-ss.txt','run.json','curl.stderr','qemu.cmd','qemu.stderr','probes.txt','login.raw','login.stderr','recheck.raw','recheck.stderr'):
    if (best/fn).is_file(): shutil.copyfile(best/fn,out/fn)
import re,ipaddress
data=(best/'console.log').read_bytes()
block=re.search(br'=== SOCKET OWNERS ===\r?\n(.*?)=== END_SOCKET_OWNERS ===',data,re.S)
if block:
    (out/'socket-owners.txt').write_bytes(block.group(1))
    sockets=[]
    owners={}
    for line in block.group(1).decode(errors='replace').splitlines():
        if line.startswith('/proc/net/'): kind=line.rsplit('/',1)[1]
        if re.match(r'^/proc/\d+ ',line): owner=line
        match=re.search(r'-> socket:\[(\d+)\]',line)
        if match: owners[match[1]]=owner
        if re.match(r'^\s*\d+: [A-Fa-f0-9]+:',line):
            f=line.split()
            host,port=f[1].split(':')
            ip=ipaddress.ip_address(b''.join(bytes.fromhex(host[i:i+8])[::-1] for i in range(0,len(host),8)))
            sockets.append((kind,str(ip),int(port,16),f[9]))
    with (out/'ports.tsv').open('w') as t:
        print("protocol","address","port","inode","owner",sep='\t',file=t)
        for row in sockets: print(*row,owners.get(row[3],'-'),sep='\t',file=t)
with (out/'http-summary.txt').open('w') as t:
    for fn in ('probes.txt','login.raw','recheck.raw'):
        if not (best/fn).exists(): continue
        blob=(best/fn).read_bytes()
        print(fn,len(blob),'bytes',file=t)
        for line in blob.split(b'\r\n\r\n',1)[0].splitlines():
            if line.lower().startswith((b'http/',b'location:',b'content-type:',b'server:')):
                print(line.decode('latin1'),file=t)
