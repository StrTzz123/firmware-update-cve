"""Copy exact serial bytes and group raw measurements. Compare HTTP bodies with extracted files."""
from pathlib import Path
import hashlib, json, os, re
out=Path(os.environ['OUT'])
w=Path(os.environ['W'])
latest=out/'malta-05'
web=w/'rootfs/sqfs/home/web/web_org'
def digest(b):
    return hashlib.sha256(b).hexdigest()
def get(p):
    return p.read_bytes() if p.is_file() else b''
def block(f,src):
    if src.exists():
        f.write(b'\n===== '+str(src.relative_to(out)).encode()+b' =====\n')
        f.write(src.read_bytes())
data=get(latest/'console.log')
(out/'console.log').write_bytes(data)
with (out/'netstat.txt').open('wb') as f:
    for d in sorted(out.glob('malta-??')):
        b=get(d/'console.log')
        if b'=== NET ' in b:
            f.write(('\n===== '+d.name+' / guest =====\n').encode())
            for m in re.finditer(rb'=== NET (\w+) ===.*?=== END \1 ===\r?\n',b,re.S):
                f.write(m.group(0))
        for label in ['startup','manual','login','repeat']:
            block(f,d/(label+'.ss'))
rows=[]
with (out/'probes.txt').open('wb') as f:
    block(f,out/'boot.log')
    for d in sorted(out.glob('malta-??')):
        block(f,d/'run.txt')
        for label in ['startup','manual','login','repeat']:
            p=d/(label+'.http')
            if not p.exists():continue
            block(f,d/(label+'.curl'))
            block(f,p)
            header,sep,body=get(p).partition(b'\r\n\r\n')
            name='login.html' if label=='login' else 'index.html'
            expected=(web/name).read_bytes()
            rows.append(dict(run=d.name,phase=label,path='/login.html' if label=='login' else '/',
               status=header.split(b'\r\n')[0].decode('latin1') or None,body_bytes=len(body),
               body_sha256=digest(body) if sep else None,source='sqfs/home/web/web_org/'+name,
               source_sha256=digest(expected),body_equals_source=(body==expected) if sep else None))
(out/'http-checks.json').write_text(json.dumps(rows,indent=2)+'\n')
for row in rows:
    print(row['run'],row['phase'],row['status'],row['body_bytes'],row['body_equals_source'])
