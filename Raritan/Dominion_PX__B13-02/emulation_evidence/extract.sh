#!/usr/bin/env bash
# Run from the fixed lab directory. $O is a new output directory for this replay.
set -euo pipefail
B=$PWD
P=$HOME/.conda/envs/iotverify/bin/python
{
  date -u
  file sample.fw
  sha256sum sample.fw
  7z l sample.fw
  7z x -o_work sample.fw
  file _work/PX-*.bin
  od -Ax -tx1 -N 432 _work/PX-*.bin
  od -Ax -tx1 -j 262400 -N 144 _work/PX-*.bin
  HOME="$B/_work" binwalk _work/PX-*.bin
  "$P" - <<'PY'
from pathlib import Path
import zlib
d=next(Path('_work').glob('PX-*.bin')).read_bytes()
off=0x40170
z=zlib.decompressobj(31)
data=z.decompress(d[off:],100000000)
end=len(d)-len(z.unused_data)
assert z.eof and end==0x4cd4a4 and len(data)==6379520
print('gzip at',hex(off),'end',hex(end),'bytes unpacked',len(data))
Path('_work/payload').write_bytes(data)
PY
  file _work/payload
  HOME="$B/_work" binwalk _work/payload
  mkdir _work/rootfs
  tar -tvf _work/payload | tee "$O/archive.txt"
  tar --no-same-owner --no-same-permissions -xf _work/payload -C _work/rootfs
  tar -tzvf _work/rootfs/appfs.tgz | tee "$O/appfs.txt"
  tar --no-same-owner --no-same-permissions -xzf _work/rootfs/appfs.tgz -C _work/rootfs
  (
    cd _work/rootfs
    file uImage appfs.tgz
    for f in bin/init bin/busybox bin/eric bin/ip lib/ld-uClibc-0.9.29.so; do
      file "$f"
      readelf -h "$f"
      readelf -d "$f" | grep NEEDED || :
    done
    tar -tzf lib/webpages.tar.gz
    tar -tzf etc/bmc.tar.gz
  )
} > "$O/layout.txt" 2>&1
(
  cd "$HOME/IotAgentQemu" || exit 1
  "$P" "$B/emu_boot_probe.py" --rootfs "$B/_work/rootfs" --probe "GET /" --json "$O/boot.json"
) > "$O/boot.log" 2>&1 && rc=0 || rc=$?
echo "$rc" > "$O/boot.exit"
# The NoWebDaemon early return prints JSON to stdout only.
if [ ! -s "$O/boot.json" ] && "$P" -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
fi
