#!/bin/bash
set -euo pipefail
cd "$B"
R="$B/_work/ram"
p="$R/mnt/mtd/ipc"
python - "$R" <<'PY'
from pathlib import Path
import sys
r=Path(sys.argv[1])
p=r/'mnt/mtd/ipc'
src=(p/'run.compat').read_text()
token='&& $_bt_/ipc_server &'
assert src.count(token)==1
(p/'run.trace').write_text(src.replace(token,'&& /bin/strace -f -yy -e trace=open,openat,ioctl,bind,listen -o /tmp/ipc.trace $_bt_/ipc_server &'))
s=(r/'init').read_text().replace('./run.compat','./run.trace').replace('=== run.compat','=== run.trace')
s=s.replace('sleep 8\nsnapshot final', '''sleep 3
echo '=== DEV TRACE ==='
grep -E 'open(at)?\\(.*"/dev/|ioctl\\(.*</dev/|bind\\(|listen\\(' /tmp/ipc.trace | head -85
echo '=== END DEV TRACE ==='
sleep 3
snapshot final''')
(r/'init').write_text(s)
PY
chmod 755 "$p/run.trace"
( cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1n > "$B/_work/initramfs.cpio.gz" )
sha256sum _work/initramfs.cpio.gz

