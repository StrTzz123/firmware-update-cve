#!/bin/bash
# Syntax, immutable input and capture verification. Does not start QEMU.
set -euo pipefail
cd ~/lab_runs/B16-22
export PYTHONDONTWRITEBYTECODE=1
export O="$PWD/out"
for f in out/*.sh; do bash -n "$f"; done
~/.conda/envs/iotverify/bin/python - <<'PY'
from pathlib import Path
import ast,json,hashlib
o=Path('out')
for s in [*o.glob('*.py'),o/'qemu-arm-log']:
    ast.parse(s.read_text(),filename=str(s))
assert len((o/'archive.list').read_bytes().splitlines())==4385
assert (o/'layout.txt').read_bytes().endswith((o/'archive.list').read_bytes())
assert (o/'layout.txt').read_text().count('hard-float ABI')==5
print('OK: helper syntax, 4385 tar entries, 5 ARM hard-float ELF headers')
j=json.loads((o/'boot.json').read_text())
assert j['outcome']=='ReachOK' and j['probes'][0]['resp_head'].encode('latin1')==(o/'harness-http.txt').read_bytes()
assert (o/'harness-netstat.txt').read_bytes() in (o/'harness-console.log').read_bytes()
for name in ['native-init','extended','preinit']:
    d=o/name
    meta=json.loads((d/'run.json').read_text())
    assert meta['returncode']==0 and not meta['remaining']
    assert (d/'netstat.txt').read_bytes() in (d/'observation.log').read_bytes()
    for r in meta['probes']:
        msg=(d/(r['name']+'.txt')).read_bytes()
        assert len(msg)==r['bytes'] and msg.startswith(r['status'].encode())
    print('OK:',name,'PID',meta['pid'],'terminated,',meta['snapshots'],'snapshots, curl',[(p['status'],p['exit']) for p in meta['probes']])
for f in ['console.log','netstat.txt','interfaces.txt','processes.txt','probes.txt','index.txt','host-ss.txt']:
    assert (o/f).read_bytes()==(o/'preinit'/f).read_bytes()
print('OK: copies of final raw evidence')
PY
sha256sum -c out/sample.sha256
if pgrep -a qemu-system | grep -F "$PWD/"; then exit 1; fi
test ! -e _work
echo 'OK: no task VM and no _work'
