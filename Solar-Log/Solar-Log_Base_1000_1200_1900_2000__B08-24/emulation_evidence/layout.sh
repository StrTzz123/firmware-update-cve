#!/usr/bin/env bash
set -eu
{
 cat out/extract.log
 cat _work/root/etc/os-release
 file _work/root/boot/*
 for prog in _work/root/{bin/busybox.nosuid,sbin/init.sysvinit,usr/sbin/lighttpd} _work/slcore/vfs/{a/bootloader,b/slcore,b/sldog}; do
   echo
   file "$prog"
   readelf -h "$prog"
   readelf -A "$prog" | grep -E 'Tag_CPU_arch:|Tag_ABI_VFP_args:'
 done
 echo 'Guest mapping: root -> / ; slcore -> /opt/slcore'
 echo 'UBIFS mode uid gid size path -> link'
 python - <<'PY'
from pathlib import Path
import json,stat,os
for name,(mode,uid,gid,mtime) in sorted(json.load(open('_work/meta.json')).items()):
    p=Path(name)
    print(stat.filemode(mode),uid,gid,p.lstat().st_size,name[6:]+(' -> '+os.readlink(p) if p.is_symlink() else ''))
PY
} >out/layout.txt 2>&1
