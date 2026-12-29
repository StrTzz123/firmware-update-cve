"""Compare curl's unmodified HTTP/1.1 body to the actual firmware page."""
from pathlib import Path
import sys, hashlib, json, re
root=Path('_work/rootfs')
t=Path(sys.argv[1])
page=root/'www/soho-ap-web/index.html'
def sha(b):
    return hashlib.sha256(b).hexdigest()
ref=page.read_bytes()
results={'page':str(page.relative_to(root)), 'page_bytes':len(ref), 'page_sha256':sha(ref), 'responses':{}}
for p in sorted(t.glob('probes*.txt')):
    raw=p.read_bytes()
    head,split,body=raw.partition(b'\r\n\r\n')
    err=p.with_suffix('.stderr')
    results['responses'][p.name]={'status':head.partition(b'\r\n')[0].decode('latin1') if split else None,
       'bytes':len(raw),'body_bytes':len(body),'body_sha256':sha(body) if split else None,
       'matches_index':body==ref,'stderr':err.read_text().strip() if err.is_file() else ''}
for label,file in [('http','host_port.txt'),('https','host_tls_port.txt')]:
    if (t/file).is_file():
        results[label+'_loopback_port']=int((t/file).read_text())
g=(t/'guest.log').read_bytes()
results['init_complete']=b'procd: - init complete -' in g
for item in ['baseline','forwarded','final']:
    m=re.search(rb'=== listeners '+item.encode()+rb' ===\r?\n(.*?)=== end listeners ',g,re.S)
    if m:
        (t/('netstat.txt' if item=='final' else 'netstat-'+item+'.txt')).write_bytes(m[1])
    m=re.search(rb'=== interfaces '+item.encode()+rb' ===\r?\n(.*?)=== listeners ',g,re.S)
    if m:
        (t/('interfaces-'+item+'.txt')).write_bytes(m[1])
(t/'result.json').write_text(json.dumps(results, indent=2)+'\n')
print(json.dumps(results, indent=2))
