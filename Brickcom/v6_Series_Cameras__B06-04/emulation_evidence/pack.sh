#!/usr/bin/env bash
set -euo pipefail
cd "$RUN"
stage="$RUN/_work/stage"
if [ -d "$stage" ]; then rm -rf -- "$RUN/_work/stage"; fi
mkdir -p "$stage/lab"
cp -a _work/squashfs/. "$stage/"
cp ~/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio_console}.ko "$stage/lab/"
install -m755 out/lab-init "$stage/lab-init"
install -m755 out/observe "$stage/lab/observe"
if [ -f "out/$1/prepare.sh" ]; then bash "out/$1/prepare.sh" "$stage"; fi
cd "$stage"
find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 > "$TMPDIR/root.cpio"
python - <<'PY'
from pathlib import Path
import stat
p=Path('../root.cpio')
def special(name,ino,major,minor,mode):
    data=name.encode()+b'\0'
    hdr=b'070701'+b''.join(b'%08x'%n for n in [ino,stat.S_IFCHR|mode,0,0,1,0,0,0,0,major,minor,len(data),0])+data
    return hdr.ljust((len(hdr)+3)&~3,b'\0')
a=p.read_bytes()
i=a.rindex(b'TRAILER!!!\0')-110
assert a[i:i+6]==b'070701'
p.write_bytes(a[:i]+special('dev/console',0x71000001,5,1,0o600)+special('dev/null',0x71000002,1,3,0o666)+a[i:])
PY
