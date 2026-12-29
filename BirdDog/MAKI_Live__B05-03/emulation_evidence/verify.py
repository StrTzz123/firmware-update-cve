from pathlib import Path
import gzip, hashlib, json, shlex, sys
from urllib.parse import urlsplit
d=Path('out')/sys.argv[1]
r=Path('_work/rootfs/app/web/www/htdocs')
rows=[]
for req in json.loads((d/'requests.json').read_text()):
    raw=(d/req['output']).read_bytes()
    header,_,body=raw.partition(b'\r\n\r\n')
    if ' 200 ' not in req['status']: continue
    url=shlex.split(req['command'])[-1]
    path=urlsplit(url).path
    file=r/(path.strip('/') or 'index.html')
    if file.is_file():
        data=file.read_bytes()
    else:
        file=Path(str(file)+'.gz')
        data=gzip.decompress(file.read_bytes())
    if b'content-encoding: gzip' in header.lower(): body=gzip.decompress(body)
    rows.append(dict(response=req['output'],uri=path,source=str(file),status=req['status'],length=len(body),response_sha256=hashlib.sha256(body).hexdigest(),original_sha256=hashlib.sha256(data).hexdigest(),identical=body==data))
(d/'integrity.json').write_text(json.dumps(rows,indent=2)+'\n')
for a in rows: print(a['response'],a['length'],a['identical'])
print('matching responses:',sum(row['identical'] for row in rows),'/',len(rows))
