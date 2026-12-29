#!/bin/bash
# B08-17 — unpack the Biamp Vidi 250 firmware container into <out>/{rootfs,miservice,customer} (read-only use of the vendor file).
# usage: unpack.sh <vendor .bin> <out dir>        (needs the iotverify conda env: unsquashfs, jefferson)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
FW="$1"; OUT="$2"
PY="$HOME/.conda/envs/iotverify/bin/python"
export PATH="$HOME/.conda/envs/iotverify/bin:$PATH"
mkdir -p "$OUT"
sha256sum "$FW"
# 1. split the OPSE container: 0x30-byte header + N x {u32 idx; u32 size; char name[40]; data; u32 additive checksum}
"$PY" -I - "$FW" "$OUT" "$HERE" <<'PYEOF'
import sys, pathlib, importlib.util
spec = importlib.util.spec_from_file_location('opse', pathlib.Path(sys.argv[3]) / 'opse.py')
opse = importlib.util.module_from_spec(spec); spec.loader.exec_module(opse)
blob = pathlib.Path(sys.argv[1]).read_bytes()
hdr, parts = opse.parse(blob)
print('magic=%s swver=%d model=%s type=%d num=%d' % (hdr['magic'], hdr['swver'], hdr['model'], hdr['type'], hdr['num']))
for idx, name, data, stored, pos in parts:
    pathlib.Path(sys.argv[2], name + '.img').write_bytes(data)
    print('  %-10s hdr@0x%06x size=%d stored_checksum=0x%08x recomputed=0x%08x' % (name, pos, len(data), stored, opse.ks_checksum(data)))
PYEOF
# 2. squashfs partitions (rootfs -> /, miservice -> /config) and the JFFS2 customer partition (-> /customer)
(cd "$OUT" && unsquashfs -p 2 -no-progress -d rootfs rootfs.img > rootfs.unsq.log 2>&1)
(cd "$OUT" && unsquashfs -p 2 -no-progress -d miservice miservice.img > miservice.unsq.log 2>&1)
(cd "$OUT" && HOME="$OUT" jefferson customer.img -d customer > customer.jeff.log 2>&1)
ls -la "$OUT"/customer/ipcamera
echo "done: $OUT/{rootfs,miservice,customer}"
