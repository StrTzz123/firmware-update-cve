#!/usr/bin/env bash
# B09-29 full-system lab: vendor kernel + vendor initrd (ext2) + emulated eMMC (4 x ext4 on virtio-blk).
# Adapted from the Codex pass (emulation_evidence/verify/{prepare,disk-virtio,ram}.sh); writes only inside <labdir>.
# usage: build_lab.sh <firmware.bin> <labdir> <poc_pkgs_dir> <scripts_dir>
set -euo pipefail
FW="$1"; L="$2"; PK="$3"; S="$4"
mkdir -p "$L/apps/boot" "$L/apps/fs" "$L/apps/fs_upd" "$L/apps/disk/poc"
gzip -dc "$FW" > "$L/layer.tar"
tar -xf "$L/layer.tar" -C "$L" --no-same-owner ./image
test -s "$L/image/smg500_kernel"
tail -c +65 "$L/image/smg500_initrd" > "$L/initrd.gz"
gzip -dc "$L/initrd.gz" > "$L/root.ext2"
for p in fs fs_upd; do
  gzip -dc "$L/image/smg500_$p" > "$L/$p.tar"
  tar -xf "$L/$p.tar" --no-same-owner --same-permissions -C "$L/apps"
done
# initrd copies that differ from the vendor image only by the hook /verify-init
for h in poc verify; do
  cp "$L/root.ext2" "$L/observe-$h.ext2"
  install -m 755 "$S/guest-init-$h" "$L/verify-init-$h"
  debugfs -w -R "write $L/verify-init-$h /verify-init" "$L/observe-$h.ext2" >/dev/null 2>&1
  debugfs -R "cat /verify-init" "$L/observe-$h.ext2" 2>/dev/null | cmp - "$L/verify-init-$h"
  gzip -1c "$L/observe-$h.ext2" > "$L/$h.gz"
done
# forged update packages travel on the data partition (/dev/mmcblk0p4 -> /tmp/disk)
cp "$PK"/fw_orighash.tar.gz "$PK"/fw_rehash.tar.gz "$L/apps/disk/poc/"
# eMMC stand-in: MBR with four 512 MiB partitions, 1 MiB aligned (see /etc/init.d/rc.emmc)
"$HOME/.conda/envs/iotverify/bin/python" -I - "$L/media.raw" <<'PY'
import struct, sys
mbr = bytearray(512)
for i in range(4):
    struct.pack_into('<B3sB3sII', mbr, 446 + 16 * i, 0, b'\xfe\xff\xff', 0x83, b'\xfe\xff\xff', 2048 + i * 1048576, 1048576)
mbr[-2:] = b'\x55\xaa'
with open(sys.argv[1], 'xb') as f:
    f.write(mbr)
    f.truncate(2049 * 1024 ** 2)
PY
offset=1
for part in boot fs fs_upd disk; do
  mkfs.ext4 -q -F -L "$part" -b 4096 -O '^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit' -d "$L/apps/$part" \
      -E "offset=$((offset * 1024 * 1024)),nodiscard,root_owner=0:0" -m 0 "$L/media.raw" 131072
  offset=$((offset + 512))
done
echo "--- media.raw partitions"; true
fdisk -l "$L/media.raw" 2>&1 | grep -E "media.raw[1-4]" || true
echo "--- partition 4 (data) content"
debugfs -R 'ls -l /poc' "$L/media.raw?offset=$((1537 * 1024 * 1024))" 2>/dev/null || true
( cd "$L" && rm -f layer.tar observe-poc.ext2 observe-verify.ext2 verify-init-poc verify-init-verify )
ls -la "$L" | awk '{print $5, $NF}'
sha256sum "$L/image/"* | sed "s#$L/##"
