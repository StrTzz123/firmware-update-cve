#!/usr/bin/env python3
from pathlib import Path
import hashlib,json,os
base=Path.home()/'lab_runs/B14-22'
out=Path(os.environ['B14_OUT'])
index=(base/'_work/guest/www/index.html').read_bytes()
digest=lambda b:hashlib.sha256(b).hexdigest()
results=[]
lines=[f'index.html {len(index)} bytes SHA256 {digest(index)}']
for folder in (out,out/'extended'):
    run=json.loads((folder/'run.json').read_text())
    observations=[]
    for req in run['requests']:
        raw=(folder/req['file']).read_bytes()
        if req['exit'] or not raw: continue
        body=raw.partition(b'\r\n\r\n')[2]
        obs=dict(file=req['file'],length=len(body),sha256=digest(body),matches_index=body==index)
        observations.append(obs)
        lines.append(str((folder/req['file']).relative_to(out))+' '+json.dumps(obs))
    serial=(folder/'console.log').read_bytes()
    results.append(dict(mode='native_rcS' if folder==out else 'supplementary_startup',
                        rc_end_marker=b'B14: last S99 script reached' in serial,
                        lan_set_by_helper=b'B14: no configured LAN address' in serial,
                        http_comparisons=observations,**run))
(out/'body-check.txt').write_text('\n'.join(lines)+'\n')
hlog=(out/'boot.log').read_text(errors='replace').splitlines()
orig=out/'boot.json'
summary={'source':'summarize.py (custom QEMU run summary, not emu_boot_probe.py output)',
         'arch':'mipseb','image':'WAB-5010-V2-Build20200108101353-EN.ubin',
         'harness':{'exit':int((out/'boot.exit').read_text()),'log':'boot.log',
                    'last_line':hlog[-1] if hlog else None},
         'outcome':'PartialBoot_HTTPIndexVerified' if any(o['matches_index'] for o in results[0]['http_comparisons']) else 'SeeRunLogs',
         'host_port':results[0]['guest_to_localhost']['80'],'runs':results}
dest=orig if not orig.exists() else out/'custom-summary.json'
dest.write_text(json.dumps(summary,indent=2)+'\n')
print('\n'.join(lines))
