#!/bin/bash
# B10-26: read-only extraction of the vendor package (never modifies the firmware file).
#   install.bin = big-endian RPM container -> payload = gzip(newc cpio with kernel.ubi, rootfs.ubi, u-boot, ...)
#   rootfs.ubi  = UBI image -> UBIFS volume "rootfs" (MIPS32 BE, uClibc)
# usage: extract.sh <firmware.bin> <work_dir>        (prints the rootfs directory)
# needs: PATH with 7z (16.02), cpio, ubireader_extract_files (conda env iotverify)
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
FW=$1; W=$2
mkdir -p "$W/rpm" "$W/ubi"
W=$(cd "$W" && pwd)                                              # absolute: the script changes directory below
sha256sum "$FW"
# 7z 16.02 unpacks the RPM headers and the inner gzip; stdout is already the SVR4 newc cpio
7z x -so "$FW" > "$W/main.cpio"
(cd "$W/rpm" && cpio -idm --no-absolute-filenames < "$W/main.cpio")
ls -l "$W/rpm"
ubireader_extract_files -o "$W/ubi" "$W/rpm/rootfs.ubi" > "$W/extract.log" 2>&1 || true   # device nodes fail as non-root
R=$(ls -d "$W"/ubi/*/rootfs | head -1)
# ubireader drops the execute bits of regular files; qemu-user refuses ELFs without them
for f in $(find "$R" -type f -size +1k); do
  if [ "$(head -c 4 "$f" | od -An -tx1 | tr -d ' \n')" = "7f454c46" ]; then chmod u+x "$f"; fi
done
echo "rootfs: $R"
