"""Join one in-guest socket table to same-snapshot process fd links."""
import ipaddress, re
from pathlib import Path
o=Path(__file__).resolve().parent
buf=(o/'console.log').read_bytes().decode('utf-8','replace').replace('\r','')
def addr(h):
    b=bytes.fromhex(h)
    return str(ipaddress.ip_address(b''.join(b[i:i+4][::-1] for i in range(0,len(b),4))))
rows=[]
for key,end in [('netstat begin','netstat end'),('netstat final','last ps')]:
    part=buf.split('=== LAB: '+key+' ===',1)[1].split('=== LAB: '+end+' ===',1)[0]
    mapping={}
    for pid,name,inode in re.findall(r'/proc/(\d+) (\S+) socket:\[(\d+)\]',part):
        mapping.setdefault(inode,set()).add((pid,name))
    proto=None
    for line in part.splitlines():
        if line.startswith('>>> /proc/net/'):
            proto=line.split('/')[-1]
        elif proto and re.match(r'^\s*\d+: [0-9a-fA-F]+:',line):
            p=line.split()
            if p[3]!=('0A' if proto.startswith('tcp') else '07'):continue
            local,port=p[1].split(':')
            for pid,name in sorted(mapping.get(p[9],{('?','?')})):
                rows.append((key.split()[-1],proto,addr(local),int(port,16),p[9],pid,name))
assert rows
with (o/'ports.tsv').open('w') as f:
    print('snapshot','proto','address','port','inode','guest_pid','process',sep='\t',file=f)
    for row in sorted(rows): print(*row,sep='\t',file=f)
