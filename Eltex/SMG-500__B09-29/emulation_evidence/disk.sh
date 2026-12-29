#!/bin/bash
set -euo pipefail
cd "$W"
# rc.emmc uses four 512 MiB primary partitions. Only the middle two have supplied content.
mkdir -p seed/{boot,disk,fs,fs_upd}
for p in fs fs_upd; do
  tar --no-same-owner --same-permissions -xf "$p" -C seed
done
python - <<'PY'
import struct
mbr=bytearray(512)
for n in range(4):
    start=2048+n*1048576
    struct.pack_into('<B3sB3sII',mbr,446+n*16,0,b'\xfe\xff\xff',0x83,b'\xfe\xff\xff',start,1048576)
mbr[510:]=b'\x55\xaa'
with open('emmc.raw','wb') as f:
    f.write(mbr)
    f.truncate(2049*1024*1024)
PY
offset=1
for p in boot fs fs_upd disk; do
  mkfs.ext4 -q -F -L "$p" -O '^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit' -b 4096 -m 0 -d "seed/$p" -E "offset=$((offset*1048576)),nodiscard,root_owner=0:0" emmc.raw 131072
  offset=$((offset+512))
done
file emmc.raw
ls -lh emmc.raw

