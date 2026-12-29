#!/bin/bash
# Unpack the vendor firmware (read-only source) into _work/lab/b4:
#   ZIP member IPC_TVS_V2.7.24.bin -> SquashFS-LZMA rootfs at file offset 917512 (2,610,621 bytes,
#   vendor magic "shsq", unpacked with 7z because unsquashfs rejects it) -> modes/symlinks restored.
# Logs: _work/lab/out/extract.log, squashfs-list.txt, vendor-hashes.txt
set -euo pipefail
cd "$(dirname "$0")" && . ./env.sh
mkdir -p "$W"
FW="$W/IPC_TVS_V2.7.24.bin"
unzip -p "$FWZIP" IPC_TVS_V2.7.24.bin >"$FW"
{
  sha256sum "$FWZIP" "$FW"
  unzip -l "$FWZIP"
} >"$O/extract.log" 2>&1
dd if="$FW" of="$W/root.sq" iflag=skip_bytes,count_bytes skip=917512 count=2610621 status=none
7z l -slt "$W/root.sq" >"$O/squashfs-list.txt" 2>>"$O/extract.log"
rm -rf "$ROOT"
7z x -y -o"$ROOT" "$W/root.sq" >>"$O/extract.log" 2>&1
"$PY" -I "$EMU/fixup_7z.py" "$ROOT" "$O/squashfs-list.txt" >>"$O/extract.log"
(cd "$ROOT" && sha256sum bin/busybox bin/goahead bin/mtd_write bin/nvram_daemon etc_ro/inittab \
    etc_ro/rcS sbin/internet.sh etc_ro/web/cgi-bin/upload.cgi) >"$O/vendor-hashes.txt"
cat "$O/vendor-hashes.txt"
