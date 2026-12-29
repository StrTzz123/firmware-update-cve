#!/bin/bash
set -euo pipefail
# For use after the baseline run. Keep results independent of the baseline.
scripts=$(cd "$(dirname "$0")" && pwd)
export O="$O/board"
mkdir "$O"
grep -E '^TEG-3102WS +MagicNumber +0x60520004 +930X +rescue' "$W/inner/image/supportlist.txt" >"$O/model.txt"
tail -n1 "$W/rootfs/etc/rc" | grep -q '^[[:space:]]*Mercury\.snos[[:space:]]*$'
python - "$scripts" <<'BOARD_PY'
from pathlib import Path
import sys,os,zlib,struct
s=Path(sys.argv[1])
w=Path(os.environ['W'])
o=Path(os.environ['O'])
def envfile(name,size,env):
    data=(env+b'\0\0').ljust(size-4,b'\0')
    (w/'addon/b14'/name).write_bytes(struct.pack('>I',zlib.crc32(data))+data)
envfile('mtd1',0x10000,b'magic_number=0x60520004\0rescue_flag=rescue')
envfile('mtd2',0x1000,b'ubi_recovery=0')
g=(s/'guest-init.sh').read_text().replace('\n(\n','\n'+(s/'guest-board.sh').read_text()+'\n(\n',1)
g=g.replace('    ps\n','    ps\n    ls -l /mnt/data/iss_config/current_config/iss.conf /mnt/data/iss_config/current_config/SNCSR.conf\n    md5sum /mnt/data/iss_config/current_config/iss.conf /bin/iss_0x60520004.conf\n')
(o/'guest-init.sh').write_text(g)
BOARD_PY
install -m 755 "$O/guest-init.sh" "$W/addon/b14/init"
(cd "$W/addon" && printf '%s\n' b14 b14/init b14/mii.ko b14/pcnet32.ko b14/mtd1 b14/mtd2 | cpio --quiet -o -H newc --owner=0:0 >"$W/addon-board.cpio")
cat "$W/init.cpio" "$W/addon-board.cpio" | gzip -1n >"$W/malta.cpio.gz"
CHECK_ASSETS=yes python "$scripts/boot-malta.py"

