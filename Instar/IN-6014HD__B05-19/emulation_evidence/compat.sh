#!/bin/bash
set -euo pipefail
cd "$B"
R="$B/_work/ram"
p="$R/mnt/mtd/ipc"
cp out/guest-compat.sh "$R/init"
chmod 755 "$R/init"
python - "$p" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
orig=(p/'run').read_bytes()
new=orig.replace(rb'$(($1 \+ 1))',b'$(($1 + 1))').replace(rb'$(($_bb_ \* 3600 \+ $_ba_ \* 60))',b'$(($_bb_ * 3600 + $_ba_ * 60))')
assert len(orig)-len(new)==4
(p/'run.compat').write_bytes(new)
for n in ('conf','conf.new'):
    path=p/n/'config_net.ini'
    src=path.read_bytes()
    path.write_bytes(b''.join(line.replace(b'"y ',b'"n ') if line.startswith(b'dhcp ') else line for line in src.splitlines(keepends=True)))
PY
chmod +x "$p/run.compat"
sha256sum "$p"/{run,run.compat,tmpfs/ipc_server}
grep -H -E '^(dhcp|ipaddr)' "$p"/{conf,conf.new}/config_net.ini
( cd "$R" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1n > "$B/_work/initramfs.cpio.gz" )
sha256sum _work/initramfs.cpio.gz

