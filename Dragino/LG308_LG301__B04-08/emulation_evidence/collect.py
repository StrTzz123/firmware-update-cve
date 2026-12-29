"""Keep raw logs per attempt. The index and checks are derived data."""
import hashlib,json,os,re,shutil,sys
from pathlib import Path
base=Path.home()/'lab_runs/B04-08'
out=Path(os.environ.get('RUNOUT',str(base/'out')))
selected=out/sys.argv[1]
assert selected.resolve().is_relative_to((base/'out').resolve())
def read(p):
    return p.read_text(encoding='utf-8',errors='replace')
def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
# On unhandled Python exceptions the supplied tool exits before writing --json.
if not (out/'boot.json').exists():
    dump(out/'boot.json',dict(source='collect.py, derived from boot.log and boot.rc',tool_emitted_json=False,
       outcome=None,host_port=None,probes=[],exit_code=int(read(out/'boot.rc')),error=read(out/'boot.log').strip().splitlines()[-1]))
for filename in ('console.log','observer.log','netstat.txt','interfaces.txt','status.txt','logread.txt','guest-http.txt','qemu.log','qemu.txt','host-ss.txt','probes.txt','landing.txt','run.json'):
    p=selected/filename
    if p.is_file(): shutil.copyfile(p,out/filename)
checks=[]
attempts=[]
for attempt in sorted(out.glob('[0-9][0-9]-*')):
    if not (attempt/'run.json').is_file(): continue
    r=json.loads(read(attempt/'run.json'))
    console=read(attempt/'console.log')
    r['directory']=attempt.name
    r['rcS_end_marker']='rcS reached S99zz_observe' in console
    r['procd_init_complete_logged']='procd: - init complete -' in read(attempt/'observer.log')
    if (attempt/'landing.raw').exists():
        r['landing_status']=(read(attempt/'landing.raw').splitlines() or [''])[0]
    for i,probe in enumerate(r['probes'],1):
        b=(attempt/f'http-{i}.raw').read_bytes()
        if b.startswith(b'HTTP/1.1 200 '):
            origin='www/index.html' if probe['path']=='/' else 'www/home.html'
            body=b.split(b'\r\n\r\n',1)[1]
            orig=(base/'_work/rootfs'/origin).read_bytes()
            checks.append(dict(attempt=attempt.name,path=probe['path'],response=f'http-{i}.raw',
                               body_bytes=len(body),rootfs=origin,identical=body==orig,
                               sha256_body=hashlib.sha256(body).hexdigest(),sha256_original=hashlib.sha256(orig).hexdigest()))
    attempts.append(r)
dump(out/'http-checks.json',checks)
dump(out/'summary.json',dict(source='collect.py',harness=json.loads(read(out/'boot.json')),
    selected=selected.name,attempts=attempts))
