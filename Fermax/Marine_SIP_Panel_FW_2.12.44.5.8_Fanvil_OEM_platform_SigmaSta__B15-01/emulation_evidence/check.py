"""Summarize files as recorded, retaining the raw evidence separately."""
from pathlib import Path
import json,re,hashlib
o=Path(__file__).resolve().parent
for name in ('boot','observed'):
    x=json.loads((o/(name+'.json')).read_text())
    assert x==json.loads((o/(name+'.log')).read_text())
    print(name,x['outcome'],x['host_port'],x['readiness'])
for d in ['stock','normal','maintenance','noaudio','managed']:
    c=(o/d/'console.log').read_bytes()
    print(d, (o/d/'run.log').read_text().strip(), 'power down:',b'Power down' in c)
    print((o/d/'netstat.txt').read_text().strip())
for d in ['http','maintenance/8080_http','noaudio/80_http','managed/80_http','managed/assets_http','managed/repeat_http']:
    for f in sorted((o/d).glob('*.http')):
        data=f.read_bytes()
        title=re.search(b'<title>(.*?)</title>',data,re.I)
        print(str(f.relative_to(o)),len(data),hashlib.sha256(data).hexdigest(),data.split(b'\n')[0].strip(),title[1][:70] if title else '',f.with_suffix('.stderr').read_bytes().strip())
for d in ['http','maintenance/8080_http']:
    print(d,'status == upgrade:',(o/d/'status.http').read_bytes()==(o/d/'upgrade.http').read_bytes())
c=(o/'managed/console.log').read_bytes()
print('Before and after supervisor check:')
for line in c.splitlines():
    if re.search(br'^(\d+\.\d+ \d+\.\d+|WATCHDOG_CHECK)|\{callManager\}|/[I]10V\s*$',line):
        print(line.decode('ascii','replace'))
