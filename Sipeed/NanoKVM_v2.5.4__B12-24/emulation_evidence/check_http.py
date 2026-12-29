"""Compare the raw HTTP homepage payload to the extracted /kvmapp/server/web/index.html."""
import hashlib,json,http.client,io,sys
from pathlib import Path
class Response:
    def __init__(self,blob): self.blob=blob
    def makefile(self,*args): return io.BytesIO(self.blob)
target=Path('_work/rootfs/kvmapp/server/web/index.html').read_bytes()
sha=lambda d:hashlib.sha256(d).hexdigest()
data={'index_size':len(target),'index_sha256':sha(target),'requests':[]}
for f in sorted(Path('out').glob('response*'+sys.argv[1]+'.http')):
    raw=f.read_bytes()
    x={'file':f.name,'total_bytes':len(raw)}
    if raw:
        r=http.client.HTTPResponse(Response(raw))
        r.begin()
        body=r.read()
        x.update(status=r.status,body_bytes=len(body),body_sha256=sha(body),same_as_index=(target==body))
    data['requests'].append(x)
print(json.dumps(data,indent=2))
