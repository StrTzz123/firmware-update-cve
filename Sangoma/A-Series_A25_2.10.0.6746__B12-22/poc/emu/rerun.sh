#!/usr/bin/env bash
# B12-22 -- full-system QEMU boot of the VxWorks runtime that ships inside the firmware (ONE VM, loopback only).
#
# usage: rerun.sh <2_10_0_6746_A25_firmware.z> <scratch dir> [seconds, default 90]
#
#  1. unpack the container (unpack_phon01mimg.py) and take image.bin (the decoded "image.z" entry)
#  2. build the derived files with build.sh (ROM stubs, peripheral adaptations on a COPY, flash model);
#     all hashes are listed in <scratch>/out/build-check.txt
#  3. boot the unmodified image for 3 s (it faults on the Broadcom-only peripheral window)
#  4. boot the adapted copy, send GET / through 127.0.0.1:<forwarded port>, dump the firmware console ring
#     buffer from guest RAM (out/extended/tty-buffer.log) and keep the QEMU trace (out/extended/qemu.log)
# The firmware file is only read.  Nothing leaves the host: the user-mode network is "restrict=on" and the
# only forward is bound to 127.0.0.1.
set -euo pipefail
FW="$1"; E="$2"; SECS="${3:-90}"
HERE="$(cd "$(dirname "$0")" && pwd)"
P="$HOME/.conda/envs/iotverify/bin/python"
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
test ! -e "$E" || { echo "scratch dir $E already exists" >&2; exit 2; }
mkdir -p "$E"/{scripts,w,out,tmp}; cd "$E"
cp "$HERE"/{boot_mips.py,mmio.py,spi.py,flash.py,diagnostic.py,extended.py,evidence.py,refill.S,flashread.S,window.inc,build.sh} scripts/
cp "$FW" sample.fw && sha256sum sample.fw | tee out/sample.sha256
"$P" -I "$HERE/../unpack_phon01mimg.py" "$FW" unpack > out/unpack.log
cp unpack/x/image.bin unpack/x/backup.rfs w/
cp -r unpack/x/rootfs unpack/x/backup w/
bash scripts/build.sh "$E" | tail -1
export W="$E/w" O="$E/out" PYTHONDONTWRITEBYTECODE=1 TMPDIR="$E/tmp" TMP="$E/tmp" TEMP="$E/tmp"
"$P" scripts/boot_mips.py malta-24Kf-unmodified 24Kf --secs 3 > out/unmodified_run.log 2>&1 || true
"$P" scripts/boot_mips.py extended 24Kf --secs "$SECS" --image extended.bin --late --observe --http \
   --trace in_asm,unimp,guest_errors,invalid_mem \
   --extra="-bios $W/mask.bin -device loader,file=$W/status.be,addr=0x01ffc008,force-raw=on -device loader,file=$W/read.bin,addr=0x1900000,force-raw=on -device loader,file=$W/nor.bin,addr=0x1000000,force-raw=on" \
   > out/extended_run.log 2>&1
"$P" -I scripts/evidence.py > out/evidence_stdout.txt
rm -f w/*.ram
echo "guest console : $E/out/extended/tty-buffer.log"
echo "QEMU trace    : $E/out/extended/qemu.log   (grep -E '^0x800a0790:|^0x800a64b0:' for the /romfs/etc.tar.gz and /sflash/etc/ca code paths)"
echo "HTTP probe    : $E/out/extended/probes.txt ; exit code $(cat "$E/out/extended/curl.rc")"
