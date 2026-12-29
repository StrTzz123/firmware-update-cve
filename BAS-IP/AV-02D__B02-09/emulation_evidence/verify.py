"""Compare observed HTTP bodies with files extracted from this firmware."""
from pathlib import Path
import hashlib,json,sys
d=Path(sys.argv[1])
def sha(data):
    return hashlib.sha256(data).hexdigest()
assets={'root':'index.html','manifest':'manifest.json','css':'css/app.5a73c6c0.css','device':'static/device.js'}
records=[]
for f in sorted(d.glob('*.http')):
    raw=f.read_bytes()
    key=f.stem.split('-')[-1]
    if key not in assets: continue
    src=Path('_work/rootfs/http')/assets[key]
    original=src.read_bytes()
    headers,_,body=raw.partition(b'\r\n\r\n')
    result={'file':f.name,'status':headers.partition(b'\r\n')[0].decode('latin1'),
            'body_bytes':len(body),'body_sha256':sha(body) if body else None,
            'asset':str(src.relative_to('_work/rootfs')),'asset_bytes':len(original),
            'asset_sha256':sha(original),'identical':body==original}
    records.append(result)
print(json.dumps(records,indent=2,ensure_ascii=False))
