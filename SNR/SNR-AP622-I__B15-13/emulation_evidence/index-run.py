"""Publish a checked run into out/ while retaining the original trial directory."""
from pathlib import Path
import json,sys,shutil
o=Path('out')
t=o/sys.argv[1]
assert t.parent==o and t.name.startswith('replay-')
r=json.loads((t/'result.json').read_text())
assert r['init_complete']
for probe in ('probes-tls.txt','probes-final-tls.txt'):
    assert r['responses'][probe]['matches_index'] and r['responses'][probe]['status']=='HTTP/1.1 200 OK'
assert (t/'factory-lan.txt').read_text().strip().lower()=='52:54:00:15:13:01'
assert b'0.0.0.0:443 ' in (t/'netstat-baseline.txt').read_bytes()
assert b'procd: - init complete -' in (t/'boot-logread.log').read_bytes()+(t/'logread.log').read_bytes()
for name in ('console.log','guest.log','qemu.log','qemu.cmd','host-ss.txt','host-ss-tls.txt','netstat.txt','netstat-baseline.txt','interfaces-baseline.txt','interfaces-final.txt','boot-logread.log','logread.log','dmesg.log','timing.txt','factory-lan.txt'):
    shutil.copyfile(t/name,o/name)
for a,b in [('probes-tls','probes'),('probes-final-tls','probes-final'),('probes','probes-http'),('probes-final','probes-final-http')]:
    for suffix in ('.txt','.stderr'):
        shutil.copyfile(t/(a+suffix),o/(b+suffix))
r['source_run']=t.name
r['responses']={str(t.name+'/'+k):v for k,v in r['responses'].items()}
(o/'run-summary.json').write_text(json.dumps(r,indent=2)+'\n')
