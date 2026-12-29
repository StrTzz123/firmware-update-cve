#!/usr/bin/env bash
set -eu
unsquashfs -lln _work/ubi_rootfs.img > "$O/squashfs-layout.txt" 2> "$O/list.err"
mv "$W/rootfs" "$W/first-rootfs"
mv "$O/layout.txt" "$O/layout-first.txt"
rc=0
(umask 000; unsquashfs -processors 4 -no-progress -d _work/rootfs _work/ubi_rootfs.img) > "$O/reextract.log" 2>&1 || rc=$?
echo "unsquashfs rc=$rc" >> "$O/reextract.log"
test "$rc" -eq 0 || test "$rc" -eq 2
python - > "$O/metadata-check.txt" <<'PY'
import stat,os
from pathlib import Path
root=Path('_work/rootfs')
first=Path('_work/first-rootfs')
listing=(Path(os.environ['O'])/'squashfs-layout.txt').read_text().splitlines()
diff=0; total=0; wrong=[]; changed=0
for line in listing:
    mode=line[:10]
    assert line.split()[1]=='0/0'
    rel=line.split('squashfs-root',1)[1].lstrip('/').split(' -> ',1)[0]
    if rel=='dev/console':
        print(line,'=> restored as 5:1 by pack.py'); continue
    src=first/rel
    dest=root/rel
    if stat.filemode(src.lstat().st_mode)!=mode: diff+=1
    if stat.filemode(dest.lstat().st_mode)!=mode: wrong.append((rel,mode,stat.filemode(dest.lstat().st_mode)))
    if mode[0]=='-' and src.read_bytes()!=dest.read_bytes(): changed+=1
    if mode[0]=='l': assert os.readlink(src)==os.readlink(dest)
    if rel in ['www/index.html','www/cgi-bin/luci','bin/busybox','etc/hosts']:
        print(rel,'expected',mode,'first',stat.filemode(src.lstat().st_mode),'rerun',stat.filemode(dest.lstat().st_mode))
    total+=1
print('Checked',total,'paths. Mode discrepancies: first',diff,'rerun',len(wrong),'file content differences',changed)
for entry in wrong[:15]: print(entry)
assert not wrong and not changed
PY
bash "$O/layout.sh"
