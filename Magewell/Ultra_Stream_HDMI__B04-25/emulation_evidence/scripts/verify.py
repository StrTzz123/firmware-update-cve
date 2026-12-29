"""Reconcile guest listening sockets with process file descriptors and recheck HTTP bodies."""
from pathlib import Path
from collections import defaultdict
from hashlib import sha256
import os,re,json,socket
O=Path(os.environ['O'])
W=Path(os.environ['W'])
result=json.loads((O/'result.json').read_bytes())
out=['snapshot\ttransport\tbind\tport\tinode\tpid/comm']
for moment in ('','-late'):
    lines=(O/f'sockets{moment}.txt').read_text().splitlines()
    owners=defaultdict(list)
    bindings=[]
    for line in lines:
        if line.startswith('FILE /proc/net/'):
            proto=line.rsplit('/',1)[-1]
        elif line.startswith('OWNER '):
            _,pid,name=line.split()
        elif m:=re.search(r' -> socket:\[(\d+)\]',line):
            owners[m[1]].append(pid+'/'+name)
        elif re.match(r'^\s*\d+:\s+[A-F0-9]+:',line):
            cells=line.split()
            if cells[3]!= ('0A' if proto.startswith('tcp') else '07'): continue
            addr,port=cells[1].split(':')
            octets=b''.join(bytes.fromhex(addr[i:i+8])[::-1] for i in range(0,len(addr),8))
            ip=socket.inet_ntop(socket.AF_INET if len(octets)==4 else socket.AF_INET6,octets)
            bindings.append((proto,ip,int(port,16),cells[9]))
    for proto,ip,port,inum in sorted(bindings,key=lambda x:(x[0],x[2],x[1])):
        out.append('\t'.join([moment.strip('-') or 'ready',proto,ip,str(port),inum,','.join(owners[inum]) or 'unknown']))
(O/'listeners.tsv').write_text('\n'.join(out)+'\n')
print('\n'.join(out))
print('Firmware sample SHA-256',sha256(Path('sample.fw').read_bytes()).hexdigest())
print('Guest PID 1 and firmware init:',result['rc5_complete'],'observer:',result['observations_complete'])
print('Serial bytes:',result['console_bytes'])
assert result['console_bytes']==(O/'console.log').stat().st_size
for name in ('dmesg.log','netstat.txt','netstat-late.txt','state.txt','state-late.txt','sockets.txt','sockets-late.txt'):
    data=(O/name).read_bytes()
    assert data and data in (O/'console.log').read_bytes(),name
for h in result['http']:
    data=(O/h['file']).read_bytes()
    assert data in (O/'probes.txt').read_bytes()
    head,sep,body=data.partition(b'\r\n\r\n')
    assert len(body)==h['body_bytes']
    if m:=re.search(br'(?im)^Content-Length:\s*(\d+)',head):
        assert int(m[1])==len(body)
    digest=sha256(body).hexdigest()
    if h.get('firmware_path'):
        src=(W/'e/rootfs'/h['firmware_path']).read_bytes()
        assert (src==body)==h['matches_firmware'] and h['sha256']==digest
    print(h['file'],h['status'],len(body),digest,'firmware_match='+str(h.get('matches_firmware','n/a')))
print('Recorded responses and console extracts checked.')
