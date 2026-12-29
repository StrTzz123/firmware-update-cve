#!/bin/bash
set -eu
cd _work
mkdir -p dom_bin
cp bzImage svr_image.gz dom_bin/
for label in dom_bin dom_data; do
 args=()
 if [[ $label = dom_bin ]]; then args=(-d dom_bin); fi
 truncate -s 256M "$label.fs"
 mkfs.ext3 -q -F -L "$label" -b 4096 -I 128 -O none,has_journal,filetype,sparse_super,large_file -E lazy_itable_init=0,lazy_journal_init=0 "${args[@]}" "$label.fs"
done
python - <<'PY'
import struct, shutil
mbr=bytearray(512)
mbr[510:]=b'\x55\xaa'
with open('dom.raw','wb') as disk:
    for i,label in enumerate(['dom_bin','dom_data']):
        lba=2048+i*524288
        struct.pack_into('<B3sB3sII',mbr,446+16*i,0,b'\xfe\xff\xff',0x83,b'\xfe\xff\xff',lba,524288)
        disk.seek(lba*512)
        with open(label+'.fs','rb') as part: shutil.copyfileobj(part,disk)
    disk.seek(0)
    disk.write(mbr)
PY
file dom.raw dom_bin.fs dom_data.fs
