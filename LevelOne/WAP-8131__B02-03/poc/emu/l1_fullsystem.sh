#!/usr/bin/env bash
# B02-03 -- Level-1 emulation: boot the vendor firmware in QEMU (full system) and push an image
# through the vendor web interface exactly as the browser does (multipart POST to
# /cgi-bin/sys_mamage?opcode=5&reset=<0|1>). One VM at a time; nothing is uploaded to any real host.
#
# usage: l1_fullsystem.sh <workdir> <outdir> <image.ubin> <reset 0|1> [probe-only]
#   needs unpack.sh output in <workdir>/x and prep_kernel.sh output in <workdir>/emu
# Writes console.log, HTTP request/response files and result.json to <outdir>.
# Exit code: 0 = session ran (look at result.json / console.log for what happened), 1 = harness problem.
set -u
W=$1; O=$2; IMG=$3; RESET=$4; MODE=${5:-upload}
HERE=$(cd "$(dirname "$0")" && pwd)
LAB=$W/emu/lab
for f in "$W/x/rootfs/init" "$W/emu/dl/linux" "$LAB/virtio_net.ko" "$LAB/mtd.ko" "$LAB/nic.bin"; do
	[ -e "$f" ] || { echo "HARNESS ERROR: missing $f (run unpack.sh / prep_kernel.sh first)"; exit 1; }
done
for f in "$HERE"/lab/{start,watch,network,proc_mtd,mtd.wrap,ubiformat.wrap}; do cp "$f" "$LAB/"; done
chmod 755 "$LAB/start" "$LAB/watch" "$LAB/mtd.wrap" "$LAB/ubiformat.wrap"
if [ "$MODE" = probe-only ]; then UPMODE=none; else UPMODE=multipart; fi
# /lab/watch must only see the vendor rootfs + lab files: make sure no older lab dir was packed
rm -rf "$W/x/rootfs/lab"
python3 -I "$HERE/pack.py" "$W/x/rootfs" "$LAB" "$W/emu/fw.cpio.gz" || { echo "HARNESS ERROR: pack.py failed"; exit 1; }
python3 -I "$HERE/vm.py" "$W" "$O" "$IMG" "$RESET" "$UPMODE" 2>&1 | sed 's/"qemu": ".*",//'
rc=${PIPESTATUS[0]}
[ $rc -eq 0 ] || { echo "HARNESS ERROR: vm.py exit $rc"; exit 1; }
grep -q '"stop_reason": "timeout waiting for READY"' "$O/result.json" && { echo "HARNESS ERROR: guest never became ready"; exit 1; }
exit 0
