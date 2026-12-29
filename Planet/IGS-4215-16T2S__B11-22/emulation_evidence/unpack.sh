#!/bin/bash
set -euo pipefail
cd "$BASE"
sha256sum -c "$O/sample.sha256"
mkdir -p "$W/zip" "$W/rootfs"
unzip -o sample.fw 'IGS-4215-16T2S_v1.305b241008.bix' -d "$W/zip"
binwalk "$W"/zip/*.bix >"$O/binwalk.txt"
python - <<'PY'
import gzip, pathlib, struct, zlib
w=pathlib.Path('_work')
b=next((w/'zip').glob('*.bix')).read_bytes()
assert b[:4]==bytes.fromhex("83800000") and len(b)-64==int.from_bytes(b[12:16],"big")
assert zlib.crc32(b[64:])==int.from_bytes(b[24:28],"big")
d=gzip.decompress(b[64:])
(w/'vmlinux_org.bin').write_bytes(d)
a=gzip.decompress(d[0x285000:])
assert a[:6]==b'070701'
(w/'initrd').write_bytes(a)
print("kernel+initramfs",len(d),"newc",len(a))
PY
binwalk "$W/vmlinux_org.bin" >"$O/binwalk_kernel.txt"
cpio -itv <"$W/initrd" >"$O/initramfs.list"
# Device nodes remain in the original CPIO for QEMU, not on the host.
(cd "$W/rootfs" && cpio -idm --no-absolute-filenames --no-preserve-owner -f 'dev/*' <../initrd) >"$O/cpio-no-dev.log" 2>&1
bash "$O/unpack_sq.sh" >"$O/unpack_sq.log" 2>&1
bash "$O/layout.sh"
