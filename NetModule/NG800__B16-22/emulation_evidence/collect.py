"""Check byte-for-byte extracts and collect final-boot copies without editing raw logs."""
from pathlib import Path
import json, os, shutil, re
o=Path(os.environ['O'])
assert (o/'layout.txt').read_bytes().endswith((o/'archive.list').read_bytes())
rows=[]
if (o/'boot.json').exists():
    j=json.loads((o/'boot.json').read_bytes())
    assert (o/'boot.json').read_bytes()==(o/'boot.log').read_bytes().rstrip()
    raw=o/'harness-http.txt'
    if raw.exists(): assert raw.read_bytes()==j['probes'][0]['resp_head'].encode('latin1')
    if (o/'harness-netstat.txt').exists():
        assert (o/'harness-netstat.txt').read_bytes() in (o/'harness-console.log').read_bytes()
    rows.append(dict(run='harness',result=j.get('outcome'),host_port=j.get('host_port'),
                     http=j.get('readiness',{}).get('http_status') if j.get('readiness') else None))
rows.append(dict(run='stock',console_bytes=(o/'stock-console.log').stat().st_size,
                 exit_value=re.findall(r'timeout_exit=(\d+)',(o/'stock-run.txt').read_text())))
for tag in ['native-init','extended','preinit']:
    d=o/tag
    j=json.loads((d/'run.json').read_bytes())
    assert j['remaining']==[]
    c=(d/'console.log').read_bytes()
    raw=(d/'observation.log').read_bytes() or c
    for name in ['netstat','interfaces','processes','logs','uptime']:
        f=d/(name+'.txt')
        if f.exists():
            assert f.read_bytes() in raw, str(f)
    for r in j['probes']:
        body=(d/(r['name']+'.txt')).read_bytes()
        assert len(body)==r['bytes']
        assert body.startswith(r['status'].encode('ascii'))
    rows.append(dict(run=tag,pid=j['pid'],start=j['start'],end=j['end'],host_port=j['host_port'],
                     startup_banner=j['banner_seen'],login_prompt=b'netbird login:' in c,
                     snapshots=j['snapshots'],missing_modules_probed=c.count(b'grep: /proc/sysinfo/modules-probed:'),
                     curl=[{k:r[k] for k in ('name','status','exit','bytes')} for r in j['probes']]))
for name in ['console.log','netstat.txt','interfaces.txt','processes.txt','probes.txt','probes.stderr','index.txt','index.stderr','host-ss.txt']:
    f=o/'preinit'/name
    if f.is_file():
        shutil.copyfile(f,o/name)
        assert f.read_bytes()==(o/name).read_bytes()
(o/'summary.json').write_text(json.dumps(rows,indent=2)+'\n')
print('Compared extracts against raw logs and captured sizes. See summary.json.')
