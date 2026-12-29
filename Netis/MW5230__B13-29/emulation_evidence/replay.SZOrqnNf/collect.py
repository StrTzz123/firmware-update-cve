#!/usr/bin/env python3
"""Keep the helper's actual output distinct from observed, derived results."""
from pathlib import Path
import json,os,shutil,hashlib,gzip,sys
out=Path(__file__).resolve().parent
base=Path(os.environ.get('B13_ROOT',out.parent))
root=base/'_work/rootfs'
selected=sys.argv[1]
info={}
for name in ('boot','retry'):
    if not (out/f'{name}.log').exists(): continue
    log=(out/f'{name}.log').read_text(errors='replace').splitlines()
    info[name]=dict(exit=int((out/f'{name}.exit').read_text()),times=(out/f'{name}.time').read_text().splitlines(),
        error=next((x for x in log if x.startswith(('ValueError:', 'RuntimeError:', 'OSError:'))),None))
tests={}
for fp in sorted(out.glob('*/result.json')):
    if fp.parent.name.startswith('replay.'): continue
    obj=json.loads(fp.read_text())
    for p in obj['probes']:
        reply=(fp.parent/p['file']).read_bytes()
        h,sep,b=reply.partition(b'\r\n\r\n')
        if sep:
            p['body_bytes']=len(b)
            p['body_sha256']=hashlib.sha256(b).hexdigest()
            p['exactly_matches']=[]
            for fname in ('index.htm','update.htm','welcome.htm'):
                original=(root/'web'/fname).read_bytes()
                if b==original: p['exactly_matches'].append('web/'+fname)
                if original.startswith(b'\x1f\x8b') and b==gzip.decompress(original): p['exactly_matches'].append('gzip -dc web/'+fname)
    tests[obj['mode']]=obj
summary=dict(source="Post-run report assembled by collect.py from logs, not JSON emitted by emu_boot_probe.py",
    arch="mipseb",helper=info,attempts=tests,selected=selected)
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
if 'boot' in info and not (out/'boot.json').exists():
    # The helper raised before serialization. Do not impute an outcome to it.
    (out/'boot.json').write_text(json.dumps(dict(source="collect.py; helper exited before writing JSON. See boot.log and summary.json",outcome=None,host_port=None,probes=[],**info['boot']),indent=2)+'\n')
d=out/selected
for f in ['console.log','netstat.txt','ss.txt','qemu.stderr.log']:
    if (d/f).is_file(): shutil.copyfile(d/f,out/f)
if (d/'root.http').exists(): shutil.copyfile(d/'root.http',out/'probes.txt')
with (out/'http-summary.txt').open('w') as stream:
    for mode,trial in tests.items():
        print(mode,'127.0.0.1:'+str(trial['host_port']),'->',trial['guest'],file=stream)
        for p in trial['probes']:
            print(' GET',p['path'],p['status'],'curl_exit='+str(p['exit']),'bytes='+str(p['bytes']),p['file'],file=stream)
            print(' ',p.get('body_bytes','-'),p.get('body_sha256','-'),p.get('exactly_matches',[]),p['error'].rstrip(),file=stream)
