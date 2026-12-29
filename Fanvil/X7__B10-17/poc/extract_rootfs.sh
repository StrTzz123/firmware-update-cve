#!/bin/bash
# Extract the UBIFS rootfs of the Fanvil X7 '.z' image (UBI image at file offset 0x289550).
# usage: extract_rootfs.sh <vendor.z> <out dir>
# Result: <out dir>/fs/4294967295/rootfs ; needs the conda env that has ubireader (iotverify).
set -eu
FW=$(realpath "$1"); OUT=$(realpath -m "$2")
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
PY=$HOME/.conda/envs/iotverify/bin/python
mkdir -p "$OUT"
[ -x "$OUT/fs/4294967295/rootfs/bin/busybox" ] && { echo "already extracted: $OUT/fs/4294967295/rootfs"; exit 0; }
tail -c +2659665 "$FW" > "$OUT/fs.ubi"                     # UBI erase count header per binwalk
# ubireader_extract_files loses the execute bits as a normal user; unpack.py keeps the modes and
# leaves the four device nodes to the guest's devtmpfs.
TMPDIR="$OUT" PYTHONDONTWRITEBYTECODE=1 "$PY" -I "$HERE/unpack.py" -k -o "$OUT/fs" "$OUT/fs.ubi" > "$OUT/extract.log" 2>&1
test -x "$OUT/fs/4294967295/rootfs/bin/busybox"
echo "rootfs: $OUT/fs/4294967295/rootfs ($(find "$OUT/fs/4294967295/rootfs" -type f | wc -c) files)"
