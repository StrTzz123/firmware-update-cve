from pathlib import Path
import json,hashlib,re
out=Path('out')
assert (out/'boot.log').read_bytes()==(out/'boot.json').read_bytes()
assert json.loads((out/'boot.json').read_text())['outcome']=='NoWebDaemon'
end=''
for name in ['sysv','services','volatile','registers','gpio','bus','uart-slot0','uart']:
 d=out/name
 meta=json.loads((d/'run.json').read_bytes())
 print(name,meta.get('pid'),meta.get('start_utc'),meta.get('end_utc'),meta.get('qemu_exit'),meta.get('stop_reason'))
 assert end<meta['start_utc']<meta['end_utc']
 end=meta['end_utc']
 if name=='uart-slot0':
  assert meta['qemu_exit']==1 and 'Unsupported PCI slot 0' in (d/'qemu.log').read_text()
  continue
 s=(d/'console.log').read_bytes()
 assert b'INIT: Entering runlevel: 3' in s
 g=(d/'guest.log').read_bytes() or s
 n=(d/'netstat.txt').read_bytes()
 assert b'=== NETSTAT' in n
 assert all(m[0] in g for m in re.finditer(rb'=== NETSTAT (\w+) ===\r?\n(.*?)=== ENDNET \1 ===',n,re.S))
 assert 'end_utc' in meta and meta['qemu_exit']==0
 for r in meta['curl']:
  raw=(d/r['output']).read_bytes()
  assert len(raw)==r['bytes']
  assert raw in (d/'probes.txt').read_bytes()
  print(' ',r['stage'],r['rc'],r['status'],len(raw))
  if raw.startswith(b'HTTP/'):
   head,body=raw.split(b'\r\n\r\n',1)
   cl=re.search(rb'(?i)Content-Length: (\d+)',head)
   if cl: assert len(body)==int(cl[1])
   print('  body bytes',len(body),'sha256',hashlib.sha256(body).hexdigest())
for leaf in ('console.log','guest.log','probes.txt','netstat.txt'):
 assert (out/leaf).read_bytes()==(out/'uart'/leaf).read_bytes()
assert hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest()==(out/'sample.sha256').read_text().split()[0]
print('OK')
