#!/bin/bash
# Build the QEMU inputs for the B02-26 full-system PoC run (vendor kernel + vendor RAM-disk rootfs,
# the latter only extended by /labinit).  Everything goes into <vmdir>.
#   usage: build_vm.sh <unpacked-dir from poc/unpack.py> <vmdir>
set -euo pipefail
X=$(realpath "$1"); V=$(realpath "$2"); HERE=$(dirname "$(realpath "$0")")
mkdir -p "$V"; cd "$V"
cp "$X/bzImage" "$X/svr_image.gz" .
# DOM disk as expected by /etc/init.d/rcS (two ext3 partitions labelled dom_bin / dom_data)
mkdir -p dom_bin && cp bzImage svr_image.gz dom_bin/
for label in dom_bin dom_data; do
 args=()
 if [[ $label = dom_bin ]]; then args=(-d dom_bin); fi
 truncate -s 256M "$label.fs"
 mkfs.ext3 -q -F -L "$label" -b 4096 -I 128 -O none,has_journal,filetype,sparse_super,large_file \
   -E lazy_itable_init=0,lazy_journal_init=0 "${args[@]}" "$label.fs"
done
python3 -I - <<'PY'
import struct, shutil
mbr = bytearray(512); mbr[510:] = b'\x55\xaa'
with open('dom.raw', 'wb') as disk:
    for i in range(2):
        lba = 2048 + i * 524288
        struct.pack_into('<B3sB3sII', mbr, 446 + 16 * i, 0, b'\xfe\xff\xff', 0x83, b'\xfe\xff\xff', lba, 524288)
        disk.seek(lba * 512)
        with open(('dom_bin', 'dom_data')[i] + '.fs', 'rb') as part: shutil.copyfileobj(part, disk)
    disk.seek(0); disk.write(mbr)
PY
# initramfs: scratch copy of the vendor rootfs image + /labinit, gzipped and XORed by 0xFF
cp "$X/rootfs.img" poc.img
printf 'write %s/labinit.sh /labinit\nset_inode_field /labinit mode 0100755\nstat /labinit\n' "$HERE" | debugfs -w -f - poc.img
python3 -I - <<'PY'
import gzip
from pathlib import Path
data = Path('poc.img').read_bytes()
gz = gzip.compress(data, compresslevel=1, mtime=0)
assert gzip.decompress(gz) == data
Path('poc.gz').write_bytes(gz.translate(bytes(range(255, -1, -1))))
print('poc.gz', len(gz))
PY
rm -f poc.img dom_bin.fs dom_data.fs
ls -l "$V"
