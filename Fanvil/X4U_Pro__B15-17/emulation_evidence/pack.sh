#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B15-17"
base=$PWD
dest="$base/_work/stage"
(
    cd "$dest"
    # Prepend console and null nodes in newc format without host mknod.
    {
        python - <<'NODES'
import stat, sys
for n, name, mode, major, minor in [(1,'dev',stat.S_IFDIR|0o755,0,0),
    (2,'dev/console',stat.S_IFCHR|0o600,5,1),(3,'dev/null',stat.S_IFCHR|0o666,1,3),
    (4,'TRAILER!!!',0,0,0)]:
    b=name.encode()+b'\0'
    fields=(n,mode,0,0,1,0,0,0,0,major,minor,len(b),0)
    rec=b'070701'+(''.join('%08x'%i for i in fields)).encode()+b
    sys.stdout.buffer.write(rec+b'\0'*(-len(rec)%4))
NODES
        find . -xdev -print0 | LC_ALL=C sort -z | cpio --null --quiet -o --owner=0:0 -H newc
    } | gzip -1n >"$base/_work/virt.cpio.gz"
)
ls -lh _work/virt.cpio.gz
cat _work/part3/buildprop.txt
