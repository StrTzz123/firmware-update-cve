#!/usr/bin/env bash
set -euo pipefail
# Prepend device nodes via newc metadata only. No mknod on the host.
python - <<'PY' > _work/boot.cpio
import sys
out=sys.stdout.buffer
for ino,(name,mode,major,minor) in enumerate([('dev',0o40755,0,0),('dev/console',0o20600,5,1),('dev/null',0o20666,1,3),('TRAILER!!!',0,0,0)],1):
    fields = [ino,mode,0,0,1,0,0,0,0,major,minor,len(name)+1,0]
    s=('070701'+''.join('%08x'%n for n in fields)+name+'\0').encode()
    out.write(s+b'\0'*(-len(s)%4))
PY
(cd _work/overlay; find . -mindepth 1 -print0 | sort -z | cpio --null --owner=0:0 --reproducible -H newc -o) >>_work/boot.cpio 2>>"${OUT:-out}/cpio.log"
cat _work/firmware.cpio.gz >> _work/boot.cpio
