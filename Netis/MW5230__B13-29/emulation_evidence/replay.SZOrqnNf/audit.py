#!/usr/bin/env python3
"""Check the Web evidence against the unpacked firmware before cleanup."""
import ast,gzip,hashlib,json,os,re,subprocess
from pathlib import Path

out=Path(__file__).resolve().parent
base=Path(os.environ.get('B13_ROOT',out.parent))
fw=base/'_work/rootfs/web'
for path in out.glob('*.py'):
    ast.parse(path.read_text())
subprocess.run(['bash','-n',str(base/'out/commands.sh')],check=True)
subprocess.run(['/bin/sh','-n',str(out/'init.sh')],check=True)
print('PASS syntax: commands.sh init.sh and Python scripts')
selected=json.loads((out/'summary.json').read_text())['selected']
assert (out/selected/'result.json').exists()
for mode in ['bridged','verified','web']:
    d=out/mode
    if not (d/'result.json').exists(): continue
    row=json.loads((d/'result.json').read_text())
    assert row['qemu_exit']==0 and len(row['probes'])==4
    assert not (d/'qemu.before.txt').read_bytes()
    assert str(row['pid'])+' ' not in (d/'qemu.after.txt').read_text()
    assert '127.0.0.1:'+str(row['host_port']) in (d/'ss.txt').read_text()
    assert 'pid='+str(row['pid'])+',' in (d/'ss.txt').read_text()
    for p in row['probes']:
        f={'/':'welcome.htm','/index.htm':'index.htm','/update.htm':'update.htm'}[p['path']]
        raw=(d/p['file']).read_bytes()
        head,body=raw.split(b'\r\n\r\n',1)
        assert len(raw)==p['bytes'] and p['exit']==0
        assert head.startswith(b'HTTP/1.1 200 OK\r\n')
        assert int(re.search(rb'(?i)Content-Length: (\d+)',head)[1])==len(body)
        assert body==(fw/f).read_bytes()
        html=gzip.decompress(body)
        print('PASS',mode,p['file'],p['path'],len(body),'bytes match /web/'+f,len(html),'inflated')
    if mode==selected:
        assert (out/'probes.txt').read_bytes()==(d/'root.http').read_bytes()
        for filename in ['console.log','netstat.txt','ss.txt']:
            assert (out/filename).read_bytes()==(d/filename).read_bytes()
        serial=(d/'console.log').read_text(errors='replace')
        assert (d/'netstat.txt').read_text().count('0.0.0.0:80 ')==3
        ino=re.search(r'00000000:0050\s+00000000:0000\s+0A(?:\s+\S+){5}\s+(\d+)',serial)[1]
        assert 'socket:['+ino+']' in serial
        print('PASS guest listening 0.0.0.0:80 x3, socket inode',ino)
    if mode=='bridged':
        assert 'END init.sh' in serial and '=== B13 flash default rc=0 ===' in serial
        table=['sample\tproto\tip\tport\tinode\tpid\tprocess']
        for phase in ('ready','last'):
            part=serial.split('=== B13 '+phase+' bridge ===',1)[1].split('=== B13 ',1)[0]
            assert re.search(r'^br0\s+\S+\s+no\s+eth0',part,re.M)
            rest=serial.split('=== B13 '+phase+' bridge ===',1)[1].split('br0       Link',1)[0]
            proc={}
            for owner in re.split(r'=== B13 owner /proc/',rest)[1:]:
                pid,app=owner.split(' ===',1)[0].split(' ',1)
                for ino in re.findall(r'socket:\[(\d+)\]',owner):
                    proc[ino]=(pid,app)
            assert len(proc)>0
            rows=set()
            for line in part.splitlines():
                a=line.split()
                if len(a)<10 or not re.fullmatch(r'\d+:',a[0]) or a[3] not in ('0A','07'): continue
                addr,port=a[1].split(':')
                ip='.'.join(str(x) for x in bytes.fromhex(addr))
                proto={'0A':'tcp','07':'udp'}[a[3]]
                pid,app=proc.get(a[9],('?','?'))
                rows.add((proto,int(port,16),app))
                table.append('\t'.join([phase,proto,ip,str(int(port,16)),a[9],pid,app]))
            assert ('tcp',80,'boa') in rows
            print('PASS',phase,sorted(rows))
        (out/'listeners.tsv').write_text('\n'.join(table)+'\n')
assert (out/'sample.sha256').read_text().split()[0]==hashlib.sha256((base/'sample.fw').read_bytes()).hexdigest()
print('PASS sample SHA256',hashlib.sha256((base/'sample.fw').read_bytes()).hexdigest())
