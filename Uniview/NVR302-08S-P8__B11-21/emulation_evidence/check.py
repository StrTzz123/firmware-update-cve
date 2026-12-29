"""Verify the raw HTTP evidence, service socket ownership and shutdown after a run."""
from pathlib import Path
import json,hashlib,re,subprocess,shutil
out=Path('out')
d=out/'final'
r=json.loads((d/'result.json').read_text())
state=(d/'state.txt').read_text(errors='replace')
net=(d/'netstat.txt').read_text(errors='replace')
console=(d/'console.log').read_text(errors='replace')
for n in ['console.log','netstat.txt','state.txt','probes.txt','host-ss.txt','result.json']:
    if (d/n).is_file(): shutil.copyfile(d/n,out/n)
orig=Path('_work/latest/rootfs/program/www/index.html').read_bytes()
print('guest:',r['guest'],'loopback:',r['host_port'],'QEMU PID:',r['pid'])
assert r['observation_done'] and r['pgrep_after']==[] and len(r['probes'])==2
assert 'B11 pidof init = 1\n' in state and 'Mongoose web server' in console
assert str(r['host_port']) in (d/'host-ss.txt').read_text()
for j,pr in enumerate(r['probes'],1):
    raw=(d/f'get{j}.raw').read_bytes()
    hdr,sep,body=raw.partition(b'\r\n\r\n')
    assert sep and hdr.startswith(b'HTTP/1.1 200 OK\r\n') and pr['exit']==0
    assert orig==body and len(orig)==pr['body_bytes']
    print('GET /',j,pr['at'],pr['status'],len(body),'bytes equal to /program/www/index.html, sha256',hashlib.sha256(body).hexdigest())
for obs in ['start','late']:
    st=state.split('=== B11 STATE '+obs+' BEGIN ===')[1].split('=== B11 STATE '+obs+' END ===')[0]
    nt=net.split('=== B11 NET '+obs+' BEGIN ===')[1].split('=== B11 NET '+obs+' END ===')[0]
    for service,proto,port in [('mongoose','tcp6',80),('daemon','udp',7788)]:
        block=st.split('B11 pidof '+service+' = ')[1].split('B11 pidof ')[0]
        pid=block.splitlines()[0].strip()
        inode_list=re.findall(r'socket:\[(\d+)\]',block)
        sockets=nt.split('=== /proc/net/'+proto+' ===')[1].split('===')[0]
        match=[line.split() for line in sockets.splitlines() if len(line.split())>=10 and line.split()[1].endswith(':%04X'%port) and line.split()[9] in inode_list]
        assert match and '-> /program/bin/'+service in block
        print(obs,service,'pid',pid,proto,port,'inode',match[0][9])
for app in ['boardagent','core','devmng','mmi_client']:
    print(app,'exit status:',re.findall('B11 '+app+r' exit=(\d+)',console))
print('No QEMU matching the run in the post-run pgrep check.')
