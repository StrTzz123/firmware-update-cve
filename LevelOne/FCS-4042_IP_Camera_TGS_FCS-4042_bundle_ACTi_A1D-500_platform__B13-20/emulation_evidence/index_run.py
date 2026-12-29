#!/usr/bin/env python3
"""Index serial snapshots and unmodified curl output. Use the serial log for raw evidence."""
from pathlib import Path
import re, json, hashlib, sys
d=Path(sys.argv[1])
fw=Path('_work')/sys.argv[2]/'rootfs'/'WebUI'
raw=(d/'console.log').read_bytes().decode('latin1').replace('\r','')
report={'version':sys.argv[2],'host_port':int((d/'host_port').read_text()),'guest':'10.0.2.15:80',
        'probe_log':'probes.txt','serial':'console.log','samples':[],'responses':[]}
for m in re.finditer(r'=== SNAP (\w+) ===\n(.*?)=== ENDSNAP \1 ===',raw,re.S):
    label,section=m.groups()
    names={}
    owner=None
    for line in section.splitlines():
        p=re.match(r'^(\w+) pid=(\d+)',line)
        if p: owner=p.groups()
        for i in re.findall(r'socket:\[(\d+)\]',line):
            if owner: names[i]=owner
    sample={'label':label,'line':raw.count('\n',0,m.start())+1,'sockets':[]}
    sample['uptime']=next((float(s.split()[0]) for s in section.splitlines() if re.match(r'^\d+\.\d+ \d+\.\d+$',s)),None)
    for s in section.splitlines():
        fields=s.split()
        if len(fields)<10 or not re.match(r'^\d+:$',fields[0]): continue
        address,_,port=fields[1].partition(':')
        if len(address) not in (8,32) or fields[3] not in ('0A','07'): continue
        proto={'0A':'tcp','07':'udp'}[fields[3]]
        inode=fields[9]
        proc,pid=names.get(inode,(None,None))
        sample['sockets'].append(dict(proto=proto+('6' if len(address)==32 else '4'),port=int(port,16),inode=inode,process=proc,pid=pid))
    report['samples'].append(sample)
for name,t,command,rc in re.findall(rb'--- (\w+) t=([.\d]+)s ---\n\$ ([^\n]+)\n.*?\[curl exit (\d+)\]',(d/'probes.txt').read_bytes(),re.S):
    name=name.decode()
    resp=(d/(name+'.http')).read_bytes()
    part=resp.partition(b'\r\n\r\n')
    body=part[-1]
    first=resp.split(b'\r\n',1)[0].decode('latin1') if resp else None
    report['responses'].append(dict(label=name,seconds=float(t),url=command.decode().split()[-1],curl_exit=int(rc),status=first,received=len(resp),
                     stderr=(d/(name+'.stderr')).read_text().strip(),body_bytes=len(body),
                     sha256_body=hashlib.sha256(body).hexdigest() if body else None,
                     matching_pages=[f.name for f in fw.glob('*.html') if body and body==f.read_bytes()]))
(d/'observed.json').write_text(json.dumps(report,indent=2)+'\n')

