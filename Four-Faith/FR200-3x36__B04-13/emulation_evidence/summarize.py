#!/usr/bin/env python3
"""Index measured outcomes. Guest TCP LISTEN/UDP binds come from netstat, not hostfwd."""
from pathlib import Path
import json,re,sys,hashlib
o=Path(sys.argv[1]).resolve()
def vid(p):
    raw=p.read_bytes()
    headers,separator,body=raw.partition(b'\r\n\r\n')
    return {'status':headers.split(b'\r\n')[0].decode('latin1') or None,
            'total_bytes':len(raw),'body_bytes':len(body),
            'body_sha256':hashlib.sha256(body).hexdigest() if body else None}
def ports(d):
    text=(d/'netstat.txt').read_text(errors='replace')
    return sorted(set(proto+'/'+port for proto,port in re.findall(r'^(tcp|udp)\s+\d+\s+\d+\s+\S+:(\d+)\s',text,re.M)))
result={}
for name in ['.','recheck']:
    d=o/name
    if not (d/'boot.json').exists():continue
    data=json.loads((d/'boot.json').read_text())
    record={k:data[k] for k in ['outcome','boot_s','host_port','port_forwards','readiness']}
    record.update(resp_bytes=data['probes'][0]['resp_bytes'])
    if name=='recheck': record.update(curl=vid(d/'probes.txt'),observed_guest_ports=ports(d))
    result['probe' if name=='.' else name]=record
for name in ['native','factory','seeded','assisted','br0','combined','staged','no-button']:
    d=o/name
    if not (d/'result.json').exists():continue
    s=json.loads((d/'result.json').read_text())
    c=(d/'console.log').read_text(errors='replace')
    result[name]={'host_port':s['host_port'],'target':s['guest'],'duration_s':s['duration_s'],
        'PID1_vendor_init':'/proc/1/exe -> /sbin/init' in c,
        'sample_uptimes':re.findall(r'=== LAB SAMPLE ([\d.]+)',c),
        'observed_guest_ports':ports(d),'curl':[dict(elapsed=r['s'],exit=r['exit'],**vid(d/(pre+'probes.txt'))) for pre,r in zip(('first-',''),s['probes'])],
        'qemu_exit':s['qemu_exit'],'stopped_by_runner':not s['exited_on_own']}
(o/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
