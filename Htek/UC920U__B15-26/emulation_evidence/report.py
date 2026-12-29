"""Index untouched per-run files. Parse status lines only, never treat QEMU's host listener as readiness."""
from pathlib import Path
import json,re,hashlib,datetime,sys
out=Path('out')
rows=[]; combined=[]
for d in sorted((p.parent for p in out.glob('*/events.log')),key=lambda x:(x/'events.log').read_text()[:30]):
    events=(d/'events.log').read_text()
    launch=re.search(r'(\S+) pid=(\d+) 127.0.0.1:(\d+) -> (\S+)',events)
    end=re.search(r'(\S+) pid=(\d+) reaped exit=(-?\d+)',events)
    assert launch and end and launch[2]==end[2],d
    if rows: assert rows[-1]['end_utc']<=launch[1]
    row=dict(run=d.name,start_utc=launch[1],end_utc=end[1],pid=int(launch[2]),reaped=True,qemu_exit=int(end[3]),
             host_port=int(launch[3]),guest=launch[4],manual_httpd=d.name.startswith('compat'),curl=[],snapshots=[])
    obs=(d/'observation.log').read_text(errors='replace')
    row['observation_complete']='=== done ===' in obs
    for t,data in re.findall(r'=== snapshot ([\d.]+) [\d.]+ ===\n(.*?)=== snapshot end ===',obs,re.S):
        lines=data.split('=== netstat ===\n')[1].split('=== end netstat ===')[0].splitlines()
        row['snapshots'].append(dict(uptime_s=float(t),sockets=[l for l in lines if l.startswith(('tcp','udp'))]))
    for name,path in [('probes','/'),('content','/content.cgi')]:
        f=d/(name+'.txt')
        if not f.exists():continue
        raw=f.read_bytes()
        status=raw.split(b'\r\n')[0].decode('latin1') if raw.startswith(b'HTTP/') else None
        code=int(re.search(name+r' curl exit=(\d+)',events)[1])
        body=raw.partition(b'\r\n\r\n')[2]
        row['curl'].append(dict(path=path,rc=code,http=status,bytes_with_headers=len(raw),body_bytes=len(body),
                                matches_data_index=bool(body) and body==Path('_work/rootfs/data/index.html').read_bytes()))
        combined.append(f"\n=== {d.name} GET {path} 127.0.0.1:{launch[3]} curl_exit={code} ===\n".encode())
        combined += [b'--- stderr ---\n',(d/(name+'.stderr')).read_bytes(),b'--- stdout ---\n',raw,b'\n']
    rows.append(row)
    print(d.name,row['pid'],row['host_port'],row['observation_complete'],len(row['snapshots']),row['curl'])
(out/'probes.txt').write_bytes(b''.join(combined))
(out/'summary.json').write_text(json.dumps(rows,indent=2)+'\n')
wire=out/'compat-wire/response.raw'
parsed=out/'compat-http/content.txt'
if wire.exists() and parsed.exists():
    raw=wire.read_bytes()
    first,sep,html=raw.partition(b'\r\n')
    final=parsed.read_bytes()
    headers,separator,body=final.partition(b'\r\n\r\n')
    result=dict(raw_length=len(raw),raw_status=first.decode('latin1'),
        html_immediately_after_status=html.startswith(b'<html>'),raw_has_header_separator=b'\r\n\r\n' in raw,
        raw_html_length=len(html),raw_html_sha256=hashlib.sha256(html).hexdigest(),
        adapted_headers=headers.decode('latin1'),adapted_has_header_separator=bool(separator),
        adapted_body_length=len(body),adapted_body_sha256=hashlib.sha256(body).hexdigest(),
        same_html=bool(html) and html==body,login_title=b'<title>VoIP Login</title>' in body)
    (out/'http_compare.json').write_text(json.dumps(result,indent=2)+'\n')
