#!/bin/bash
set -euo pipefail
cd _work
sed 's/^enable=yes/enable=no/' rootfs/etc/display.conf >display.conf
cp rootfs.img graphics.img
sed 's/^sonia_boot_print=disable/sonia_boot_print=enable/' rootfs/etc/sys_debug.conf >sys_debug.conf
cat >debugfs.cmd <<'EOF'
write ../out/observe-graphics.sh /labinit
set_inode_field /labinit mode 0100755
rm /etc/sys_debug.conf
write sys_debug.conf /etc/sys_debug.conf
set_inode_field /etc/sys_debug.conf mode 0100644
rm /etc/display.conf
write display.conf /etc/display.conf
set_inode_field /etc/display.conf mode 0100644
cat /etc/display.conf
stat /labinit
cat /etc/sys_debug.conf
EOF
debugfs -w -f debugfs.cmd graphics.img
python - <<'PY'
import gzip
from pathlib import Path
data=Path('graphics.img').read_bytes()
gz=gzip.compress(data,compresslevel=1,mtime=0)
assert gzip.decompress(gz)==data
Path('graphics.gz').write_bytes(gz.translate(bytes(range(255,-1,-1))))
PY

