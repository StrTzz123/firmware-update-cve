"""Group raw per-stage evidence and copy the last complete ttyS1 snapshot."""
from pathlib import Path
import json,re,shutil
d=Path('out')
g=(d/'diag-guest.log').read_bytes()
blocks=re.findall(rb'==BEGIN==\r*\n(.*?)==END==',g,re.S)
if not blocks: raise RuntimeError('no complete guest sampling interval')
def section(block,start,end):
    return block.split(start,1)[1].lstrip(b'\r\n').split(end,1)[0]
last=blocks[-1]
for name,start,end in [('guest-netstat.txt',b'==SOCKETS==',b'==/proc/net/tcp=='),
                       ('ifconfig.txt',b'==ADDR==',b'==SOCKETS=='),
                       ('ps.txt',b'==PROCESS==',b'==ADDR=='),
                       ('socket-owners.txt',b'==SOCKET_OWNERS==',b'==LAN==')]:
    (d/name).write_bytes(section(last,start,end))
for src,dest in [('diag-console.log','console.log'),('diag-host-ss.txt','ss.txt')]:
    shutil.copyfile(d/src,d/dest)
results={}
with (d/'probes.txt').open('wb') as raw:
    for stage in ['native','compat','diag']:
        run=(d/f'{stage}-run.log').read_text()
        fwd=re.search(r'hostfwd=tcp:([^ ]+)',run)
        info=results[stage]={'forward':fwd[1] if fwd else None,'http':[]}
        for p in sorted(d.glob(stage+'-curl-*.txt'),key=lambda x:int(x.stem.rsplit('-',1)[1]))+list(d.glob(stage+'-index.txt')):
            buf=p.read_bytes()
            info['http'].append(dict(file=p.name,endpoint='/index.asp' if p.name.endswith('-index.txt') else '/',
                                     first_line=buf.partition(b'\n')[0].rstrip(b'\r').decode('latin1'),
                                     length=len(buf),body_bytes=len(buf.partition(b'\r\n\r\n')[2])))
            raw.write(('===== '+p.name+' =====\n').encode())
            raw.write(buf)
            raw.write(b'\n')
results['diag']['guest_uptime_s']=[float(b.split()[0]) for b in blocks]
(d/'summary.json').write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n')

# Preserve the raw serial fragments, then use current Linux parsers on the
# guest's tables with /proc isolated. No connection to a running guest required.
import os, subprocess as sp, socket, struct
proc=d/'guest-proc'
net=proc/'net'
net.mkdir(parents=True,exist_ok=True)
tables=['tcp','tcp6','udp','udp6']
owners={}
for line in (d/'socket-owners.txt').read_text().splitlines():
    m=re.match(r'/proc/(\d+)/comm (\S+)',line)
    if m:
        owner=m[1]+'/'+m[2]
    m=re.search(r'socket:\[(\d+)\]',line)
    if m:
        owners.setdefault(m[1],set()).add(owner)
with (d/'listeners.tsv').open('w') as t:
    print('protocol','address','port','state','inode','observed_pid/name',sep='\t',file=t)
    for i,name in enumerate(tables):
        end=(b'==/proc/net/'+tables[i+1].encode()+b'==') if i+1<len(tables) else b'==SOCKET_OWNERS=='
        data=section(last,b'==/proc/net/'+name.encode()+b'==',end)
        (net/name).write_bytes(data)
        for line in data.decode('ascii').splitlines()[1:]:
            f=line.split()
            if len(f)<10 or (name.startswith('tcp') and f[3]!='0A') or (name.startswith('udp') and f[3]!='07'): continue
            addr,port=f[1].split(':')
            packed=b''.join(struct.pack('<I',int(addr[i:i+8],16)) for i in range(0,len(addr),8))
            addr=socket.inet_ntop(socket.AF_INET if len(packed)==4 else socket.AF_INET6,packed)
            print(name,addr,int(port,16),'LISTEN' if f[3]=='0A' else 'UNCONN',f[9],','.join(sorted(owners.get(f[9],{'-'}))),sep='\t',file=t)
for utility,target in [('netstat','netstat.txt'),('ss','guest-ss.txt')]:
    cmd=['bwrap','--unshare-net','--die-with-parent','--ro-bind','/','/','--ro-bind',str(proc.resolve()),'/proc','--dev','/dev','--',shutil.which(utility),'-lntu']
    with (d/target).open('wb') as stream:
        sp.run(cmd,env=dict(os.environ,PROC_ROOT='/proc',LC_ALL='C'),stdout=stream,stderr=sp.STDOUT,check=True)
