#!/usr/bin/env python3
"""Compare pages captured by curl --raw with the unpacked UI, without changing the evidence."""
import hashlib, http.client, io, json, sys
from pathlib import Path
root, out = map(Path, sys.argv[1:3])
meta=json.loads((out/'run.json').read_text())
class Capture:
    def __init__(self, raw): self.raw=raw
    def makefile(self, *args): return io.BytesIO(self.raw)
def sha(data): return hashlib.sha256(data).hexdigest()
for check in meta["checks"]:
    name=check['label']
    print(name, 'curl_exit',check['exit'], 'message',check['status'] or check['error'].strip())
    if not check['bytes']: continue
    response=http.client.HTTPResponse(Capture((out/(name+'.http')).read_bytes()))
    response.begin()
    body=response.read()
    print('  status',response.status, 'type',response.getheader('Content-Type'),'length',len(body),'sha256',sha(body))
    path='www/index.html' if name.endswith('-root') else 'www/main.html'
    original=(root/path).read_bytes()
    print('  /'+path,'length',len(original),'sha256',sha(original), 'identical',body==original)
print('guest',meta['guest_ip'],'port map (guest -> server loopback)',meta['guest_to_host_localhost'])
print('QEMU',meta['pid'],meta['start'],meta['end'],meta['stop'],meta['returncode'])
