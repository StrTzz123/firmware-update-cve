"""Decode MIPS little-endian /proc net captures and join to guest socket FDs."""
import re,sys,ipaddress
from pathlib import Path
def addr(a):
    v,p=a.split(':')
    bs=bytes.fromhex(v)
    ip=ipaddress.ip_address(b''.join(bs[i:i+4][::-1] for i in range(0,len(bs),4)))
    return f'[{ip}]:{int(p,16)}' if len(bs)>4 else f'{ip}:{int(p,16)}'
d=Path(sys.argv[1])
raw=(d/'guest.log').read_text(errors='replace')
rows=['uptime_s\tproto\tlocal\tremote\tstate\tinode\tobserved_fds']
for snap in raw.split('### SNAPSHOT')[1:]:
    uptime=snap.strip().split()[0] if snap.strip() else '?'
    who={}
    for line in snap.split('### FD')[-1].splitlines() if '### FD' in snap else []:
        m=re.match(r'^/proc/(\d+) (\S+)',line)
        if m: owner=m[2]+'/'+m[1]
        m=re.search(r'(\d+) -> socket:\[(\d+)\]',line)
        if m: who.setdefault(m[2],[]).append(owner+'/'+m[1])
    proto=''
    for line in snap.splitlines():
        if line.startswith('/proc/net/'):proto=line.rsplit('/',1)[1].strip()
        if proto not in ('tcp','tcp6','udp','udp6'):continue
        fields=line.split()
        if len(fields)<10 or not re.match(r'^\d+:$',fields[0]):continue
        a,b,state,inode=fields[1],fields[2],fields[3],fields[9]
        if not re.match(r'^([0-9A-F]{8}|[0-9A-F]{32}):[0-9A-F]{4}$',a):continue
        state={'0A':'LISTEN','06':'TIME_WAIT','07':'UNCONN','01':'CONNECTED'}.get(state,state)
        rows.append('\t'.join([uptime,proto,addr(a),addr(b),state,inode,','.join(who.get(inode,['-']))]))
(d/'sockets.tsv').write_text('\n'.join(rows)+'\n')
