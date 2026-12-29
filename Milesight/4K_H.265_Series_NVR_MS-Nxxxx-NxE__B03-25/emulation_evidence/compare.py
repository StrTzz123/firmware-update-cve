from pathlib import Path
from hashlib import sha256
import json
o=Path('out')
d=o/'web'
www=Path('_work/rootfs/opt/app/www/webfile/html')
result=json.loads((d/'result.json').read_text())
for key,fn in [('http.txt','home.html'),('http-index.txt','index.html')]:
    success=[pr for pr in result['probes'] if pr['file'].endswith('-'+key) and ' 200 ' in pr['status']]
    if not success:
        print(key,'no 200 response')
        continue
    pr=success[-1]
    f=d/pr['file']
    raw=f.read_bytes()
    head,body=raw.split(b'\r\n\r\n',1)
    path=www/fn
    expected=path.read_bytes()
    print(f,pr['status'],len(raw),'bytes including headers')
    print(len(body),'body bytes',sha256(body).hexdigest())
    print(path,len(expected),sha256(expected).hexdigest())
    print('byte-for-byte equal:',body==expected)
    if key=='http.txt':
        (o/'probes.txt').write_bytes(raw)
        (o/'probes.trace').write_bytes(f.with_suffix('.trace').read_bytes())
