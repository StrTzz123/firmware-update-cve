#!/bin/bash
# Preserve all vendor configuration and add a single observer file to a copy.
set -euo pipefail
cd _work
cp rootfs.img control.img
printf '%s\n' 'write ../out/observe-display.sh /labinit' 'set_inode_field /labinit mode 0100755' 'stat /labinit' | debugfs -w -f - control.img
python - <<'PY'
import gzip
from pathlib import Path
data=Path('control.img').read_bytes()
gz=gzip.compress(data,compresslevel=1,mtime=0)
assert gzip.decompress(gz)==data
Path('control.gz').write_bytes(gz.translate(bytes(range(255,-1,-1))))
PY

