#!/usr/bin/env bash
set -euo pipefail
lab=_work/system/lab
mkdir -p "$lab"
cp _work/initrd/lib/aarch64-linux-gnu/{ld-linux-aarch64.so.1,libc.so.6} _work/initrd/bin/busybox "$lab/"
extra=''
if [ "${1:-}" = "out/board-wired" ]; then extra="llc stp bridge mrp garp 8021q"; fi
for m in virtio_mmio virtio_console virtio-rng failover net_failover virtio_net $extra; do
  cp "$(find _work/initrd/lib/modules -name "$m.ko" -type f -print -quit)" "$lab/"
done
install -m 0755 out/guest-init "$lab/init"
install -m 0755 out/guest-watch "$lab/watch"
rm -f "$lab/prepare"
if [ -n "${1:-}" ]; then install -m 0755 "$1" "$lab/prepare"; fi
rm -f "$lab/env.bin" "$lab/board-late"
if [ "${1:-}" = "out/board-env" ] || [ "${1:-}" = "out/board-wired" ]; then
  install -m 0755 out/board-late "$lab/board-late"
  python - <<'ENV'
import struct,zlib
from pathlib import Path
payload=b'ethaddr=52:54:00:09:19:01\x00\x00'.ljust(0x40000-4,b'\x00')
Path('_work/system/lab/env.bin').write_bytes(struct.pack('<I',zlib.crc32(payload))+payload)
ENV
fi
(cd _work/system; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet) > _work/guest.cpio
python - <<'PY'
from pathlib import Path
with Path('_work/guest.cpio').open('ab') as f:
    for ino,name,mode,major,minor in [(1,'dev/console',0o20600,5,1),(2,'TRAILER!!!',0,0,0)]:
        f.write(b'070701'+b''.join(f'{i:08x}'.encode() for i in (ino,mode,0,0,1,0,0,0,0,major,minor,len(name)+1,0))+name.encode()+b'\0')
        f.write(b'\0'*(-f.tell()%4))
    f.write(b'\0'*(-f.tell()%512))
PY
