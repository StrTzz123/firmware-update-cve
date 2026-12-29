#!/bin/bash
source "$HOME/lab_runs/B09-29/out/verify/env.sh"
cd "$W"
mkdir -p apps/boot apps/disk
# rc.emmc creates 4 x 512 MiB, with the first partition aligned on a MiB.
"$PY" - <<'PY'
import struct
mbr=bytearray(512)
for i in range(4):
    struct.pack_into('<B3sB3sII',mbr,446+16*i,0,b'\xfe\xff\xff',0x83,b'\xfe\xff\xff',2048+i*1048576,1048576)
mbr[-2:]=b'\x55\xaa'
with open('media.raw','xb') as f:
    f.write(mbr)
    f.truncate(2049*1024**2)
PY
offset=1
for part in boot fs fs_upd disk; do
  echo "$part starts at $offset MiB"
  mkfs.ext4 -F -L "$part" -b 4096 -O '^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit' -d "apps/$part" -E "offset=$((offset*1024*1024)),nodiscard,root_owner=0:0" -m 0 media.raw 131072
  offset=$((offset+512))
done
file media.raw
printf '%s\n' '=== Firmware mount and startup references ==='
grep -E 'dev/mmcblk|512M|mount -t' rootfs/etc/init.d/rc.emmc
grep -E 'fs.*/install|/install$' rootfs/etc/init.d/rc.params
grep -E 'rcS|smg/(mgapp.sh|webspp|networkd|sysmon|cfgmngr)' rootfs/etc/inittab
grep -E '(Label: eth|IPv4_addr:|IPv4_gateway:|Web_port:)' rootfs/etc/config/cfg.yaml
