#!/usr/bin/env python3
"""Correlate guest socket inodes with their owning processes at each snapshot."""
import re,ipaddress,pathlib,os
d=pathlib.Path(os.getenv('B16_OUT','out'))
nt=(d/'netstat.txt').read_text()
s=(d/'sockets.txt').read_text()
print('stage\tprotocol\tlocal_address\tport\tstate\tinode\tpid\tcomm')
for tag,body in re.findall(r'=== SOCKETS (\w+) ===\n(.*?)=== END SOCKETS \1 ===',s,re.S):
    section=nt.split('=== NETSTAT '+tag+' ===',1)[1].split('=== END NETSTAT',1)[0]
    pids={inode:(pid,name) for inode,pid,name in re.findall(r'socket:\[(\d+)\] pid=(\d+) (\S+)',section)}
    for row in body.splitlines():
        if row.startswith('/proc/net/'): proto=row.split('/')[-1];continue
        if not re.match(r'^\s*\d+: [0-9A-Fa-f]+:',row):continue
        val=row.split()
        if (proto.startswith('tcp') and val[3]!='0A') or (proto.startswith('udp') and val[3]!='07'):continue
        addr,phex=val[1].split(':')
        b=bytes.fromhex(addr)
        ip=ipaddress.ip_address(b''.join(b[i:i+4][::-1] for i in range(0,len(b),4)))
        inode=val[9]
        print(tag,proto,str(ip),int(phex,16),'LISTEN' if val[3]=='0A' else 'UNCONN',inode,*pids.get(inode,('-','-')),sep='\t')
