#!/bin/bash
set -euo pipefail
cd _work
cp rootfs.img diagnostic.img
sed 's/^sonia_boot_print=disable/sonia_boot_print=enable/' rootfs/etc/sys_debug.conf >sys_debug.conf
cat >debugfs.cmd <<'EOF'
write ../out/observe.sh /labinit
set_inode_field /labinit mode 0100755
rm /etc/sys_debug.conf
write sys_debug.conf /etc/sys_debug.conf
set_inode_field /etc/sys_debug.conf mode 0100644
stat /labinit
cat /etc/sys_debug.conf
EOF
debugfs -w -f debugfs.cmd diagnostic.img
python - <<'PY'
import gzip
from pathlib import Path
data=Path('diagnostic.img').read_bytes()
gz=gzip.compress(data,compresslevel=1,mtime=0)
assert gzip.decompress(gz)==data
Path('diagnostic.gz').write_bytes(gz.translate(bytes(range(255,-1,-1))))
PY

