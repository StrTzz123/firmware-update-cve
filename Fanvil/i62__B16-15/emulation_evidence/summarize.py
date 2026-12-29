"""Generate per-run indices; do not modify original console or HTTP records."""
from pathlib import Path
import json, re, hashlib, shutil, shlex
out=Path(__file__).resolve().parent
base=out.parent
def digest(data):
    return hashlib.sha256(data).hexdigest()
def network_headers(b):
    return re.split(b'\r?\n\r?\n',b,maxsplit=1)
for name in ('normal','harness','post','nic'):
    print(name)
    c=(out/(name+'-console.log')).read_bytes()
    print('  serial bytes',len(c),'rc init done',b'rc init done' in c, 'sample count',c.count(b'=== B16 END ==='))
    print('  guest -> host',json.loads((out/(name+'-ports.json')).read_text()))
    net=(out/(name+'-netstat.txt')).read_bytes()
    print('  unique guest listener rows')
    for row in sorted(set(re.findall(rb'^(?:tcp|udp)[^\r\n]*',net,re.M))):
        print('   ',row.decode('utf-8','replace'))
shutil.copyfile(out/'normal-console.log',out/'console.log')
shutil.copyfile(out/'normal-netstat.txt',out/'netstat.txt')
with (out/'http-index.tsv').open('w') as f:
    print('raw_file','URL','curl_exit','status','stdout_bytes','body_bytes','body_sha256',sep='\t',file=f)
    seen=0
    pages={}
    for block in (out/'probes.txt').read_bytes().split(b'\n===== ')[1:]:
        prefix=block.split(b' ',1)[0].decode()
        url=shlex.split(block.split(b'\n',2)[1].decode())[-1]
        rc=int(re.search(rb'\[curl rc=(\d+), stdout=',block)[1])
        raw=(out/(prefix+'.http')).read_bytes()
        err=(out/(prefix+'.stderr')).read_bytes()
        assert block.split(b'\n',2)[2].startswith(raw+b'\n'+err)
        pair=network_headers(raw)
        body=pair[-1] if len(pair)==2 else b''
        pages[prefix]=body
        status=raw.split(b'\r',1)[0].decode('latin1') if raw else '-'
        print(prefix+'.http',url,rc,status,len(raw),len(body),digest(body) if body else '-',sep='\t',file=f)
        seen+=1
    print('curl records verified against separate files',seen)
    for tag in ('harness','post-8080'):
        print(tag,'status == upgrade (complete HTTP response)',(out/tag/'03.http').read_bytes()==(out/tag/'04.http').read_bytes())
        for i,path in ((0,'index.html'),(1,'html/top.html'),(2,'html/navi_gen.html'),(5,'html/upgrade.html')):
            print(tag,path,'matches unpacked file',pages.get(f'{tag}/{i:02d}')==(base/'_work/fs2296860/webroot'/path).read_bytes())
    print('same page bodies in harness and post',all(pages.get(f'harness/{i:02d}')==pages.get(f'post-8080/{i:02d}') for i in range(6)))
b=json.loads((out/'boot.json').read_bytes())
print('first result',b['outcome'],b['host_port'],b['boot_s'],b['readiness'])
print('first log and JSON agree',b==json.loads((out/'boot.log').read_bytes()))
print('I10V wait status lines',re.findall(rb'LAB I10V exit=\d+', (out/'nic-console.log').read_bytes()))
