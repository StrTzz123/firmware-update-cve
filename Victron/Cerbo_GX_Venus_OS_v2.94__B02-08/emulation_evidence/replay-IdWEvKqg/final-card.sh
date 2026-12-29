#!/bin/bash
set -euo pipefail
cd "$W"
# Both rootfs slots are exact copies. Only the new /data image carries the observer.
rm -f data.ext4
truncate -s 192M data.ext4
mkfs.ext4 -q -F -m 0 -L venus-data -E root_owner=0:0 -O ^orphan_file -d rootfs/data data.ext4
cat > dbg.cmd <<EOF
write $O/rcS.local /rcS.local
set_inode_field /rcS.local mode 0100755
write $O/rc.local /rc.local
set_inode_field /rc.local mode 0100755
write $O/final-observe.sh /lab-observe
set_inode_field /lab-observe mode 0100755
write $O/listeners.py /lab-listeners.py
ls -l /
EOF
debugfs -w -f dbg.cmd data.ext4
e2fsck -nf venus.ext4
e2fsck -nf data.ext4
python - <<'PY'
from struct import pack
from pathlib import Path
import shutil
M = 1<<20
def rec(typ,start,size):
    return pack('<B3sB3sII',0,b'\xfe\xff\xff',typ,b'\xfe\xff\xff',2048*start,2048*size)
with open('card.img','wb') as f:
    f.truncate(1024*M)
    f.seek(446)
    f.write(bytes(16)+rec(0x83,4,380)+rec(0x83,384,380)+rec(0x0f,764,260)+b'\x55\xaa')
    f.seek(764*M+446)
    f.write(rec(0x83,4,192)+bytes(48)+b'\x55\xaa')
    for pos,n,num in [(4,'venus.ext4',2),(384,'venus.ext4',3),(768,'data.ext4',5)]:
        print(f'p{num} start {pos} MiB: {n}, {Path(n).stat().st_size} bytes')
        f.seek(pos*M)
        with open(n,'rb') as rf:
            shutil.copyfileobj(rf,f,2*M)
PY
file card.img
sha256sum venus.ext4
for skip in 4 384; do
    cmp -n "$(stat -c %s venus.ext4)" -i "0:$((skip*1024*1024))" venus.ext4 card.img
    echo "cmp OK: byte-for-byte rootfs at $skip MiB"
done
