"""Decode recorded curl -i --raw output offline, leaving source bytes untouched."""
import hashlib, io, json, re, sys
from pathlib import Path
from http.client import HTTPResponse
class Recorded:
    def __init__(self,raw): self.raw=raw
    def makefile(self,*args,**kw): return io.BytesIO(self.raw)
def parse(d):
    meta=json.loads((d/'run.json').read_text())
    print('run\tserver-time\tsample\tpath\tcurl-exit\tstatus\tbytes-on-wire\tbody-bytes\tsha256(body)\ttitle')
    for req in meta['samples']:
        label=req['label']
        raw=(d/(label+'.http')).read_bytes()
        assert len(raw)==req['response_bytes']
        body=b''
        status=title='-'
        if raw:
            res=HTTPResponse(Recorded(raw))
            res.begin()
            body=res.read()
            status=str(res.status)
            title_match=re.search(rb'<title[^>]*>(.*?)</title>',body,re.I|re.S)
            if title_match: title=' '.join(title_match[1].decode('utf-8','replace').split())[:100]
            assert req['status'].split()[1]==status
        print(d.name,req['time'],label,req['request'][4:],req['rc'],status,len(raw),len(body),hashlib.sha256(body).hexdigest() if body else '-',title,sep='\t')
if __name__=='__main__':
    parse(Path(sys.argv[1]))
