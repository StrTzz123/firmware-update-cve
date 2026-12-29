#!/usr/bin/env bash
set -eu
"$P" "$S/evidence.py"
cp "$O/extended/console.log" "$O/console.log"
cp "$O/extended/tty-buffer.log" "$O/guest-tty.log"
cp "$O/extended/netstat.txt" "$O/netstat.txt"
for f in probes.txt response.raw curl-command.txt curl.rc usernet.txt ss-http.txt; do
    if [ -f "$O/extended/$f" ]; then cp "$O/extended/$f" "$O/$f"; fi
done
for f in curl.rc curl-command.txt; do
    if [ -f "$O/$f" ]; then sed -i 's/\\n$//' "$O/$f"; fi
done
"$P" - <<'PY'
import re,os,json
from pathlib import Path
O=Path(os.environ['O'])
runs=[]
for f in sorted(O.glob('*/vm.txt')):
    t=f.read_text().replace(chr(92)+'n',chr(10))
    p=re.search(r'(\S+) pid=(\d+) started',t)
    q=re.search(r'(\S+) pid=(\d+) reaped rc=(-?\d+)',t)
    if not p or not q or p[2]!=q[2]: raise SystemExit('Incomplete VM lifecycle '+str(f))
    runs.append((p[1],q[1],f.parent.name,p[2],q[3]))
runs.sort()
with (O/'vm-runs.tsv').open('w') as out:
    print('start','reaped','directory','pid','qemu_rc',sep='\t',file=out)
    for row in runs:print(*row,sep='\t',file=out)
assert all(a[1]<b[0] for a,b in zip(runs,runs[1:]))
print(len(runs),'QEMU children reaped, sequential')
PY
