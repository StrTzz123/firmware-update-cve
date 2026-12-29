#!/bin/bash
set -eu
source "$(dirname "$(readlink -f "$0")")/env.sh"
{
date -Is; hostname; sha256sum sample.fw emu_boot_probe.py
cat "$O"/{archive,tar,parts}.txt
file sample.fw "$F" _work/parts/* _work/boot.img
(cd _work/parts; md5sum -c *.md5sum)
cat _work/rootfs/etc/sysconfig/config/version
echo "== ext2 before /usr mount (including original device list) =="
7z l _work/boot.img
echo "== SquashFS /usr =="
7z l _work/parts/filesystem.bin
"$PY" - <<'PY'
from pathlib import Path
import os,stat
def records(fmt):
    raw=Path(os.environ['O'],fmt+'.list').read_text().split('----------\n',1)[1]
    for p in raw.strip().split('\n\n'):
        d=dict(l.split(' = ',1) for l in p.splitlines() if ' = ' in l)
        if 'Mode' in d: yield d
for tree,fmt in (('rootfs','ext2'),('usr','squashfs')):
    count=links=special=0
    root=Path('_work',tree)
    for d in records(fmt):
        path=root/d['Path']; mode=d['Mode']
        assert path.parent.resolve().is_relative_to(root.resolve())
        if mode[0] not in 'ld-':
            special+=1; continue
        if fmt=='squashfs':
            if mode[0]=='l':
                target=path.read_bytes()
                assert len(target)==int(d['Size'])
                path.unlink(); os.symlink(target,path)
            else:
                path.chmod({'-rw-r--r--':0o644, '-rwxr-xr-x':0o755,'drwxr-xr-x':0o755}[mode])
        if fmt=="ext2" and mode.endswith("t") and path.is_dir() and not path.is_symlink(): path.chmod(0o1777)
        st=path.lstat()
        assert stat.filemode(st.st_mode)==mode,(path,mode,stat.filemode(st.st_mode))
        if mode[0] in 'l-': assert st.st_size==int(d['Size']),(path,st.st_size,d)
        if mode.startswith('l'): links+=1
        count+=1
    print(fmt, 'mode/size checked entries:',count,'links:',links,'special nodes skipped:',special)
PY
mv _work/rootfs/usr _work/boot-usr
mv _work/usr _work/rootfs/usr
echo "== Main programs =="
for p in _work/boot-usr/bin/busybox _work/rootfs/{sbin/init,bin/busybox,bin/httpd,bin/upload,bin/loadconfig,bin/dropbearmulti,usr/local/samba/sbin/{smbd,nmbd},lib/ld-uClibc.so.0}; do
    file "$p"; file -L "$p"; readelf -h "$p"
done
echo "== Boot files and HTTP configuration =="
file _work/rootfs/var/www/cgi-bin/*.cgi
cat _work/rootfs/etc/inittab _work/rootfs/etc/init.d/rc.sysinit
grep -E 'mount |/sbin/httpd' _work/rootfs/etc/sysconfig/libexec/modules/service/{service_mount_system,service_http_start}
echo "== Combined guest tree (ext2 with /usr from SquashFS) =="
(cd _work/rootfs; find . -printf '%M %9s %p %l\n' | LC_ALL=C sort -k3)
} >"$O/layout.txt" 2>&1
