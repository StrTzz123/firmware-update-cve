#!/bin/bash
# Unpack the vendor .swu (read-only) into <work>/extract, same method as the original
# analysis report: cpio -> gunzip -> debugfs rdump.  usage: extract.sh <work dir> <vendor .swu>
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W=$(cd "$1" && pwd); FW=$2
mkdir -p "$W/extract" "$W/logs"; cd "$W/extract"
sha256sum "$FW"
cpio -idmv --no-absolute-filenames --no-preserve-owner < "$FW" > "$W/logs/extract.log" 2>&1
cpio -itv --quiet < "$FW" > "$W/logs/outer.txt"
gzip -dc venus-image-cerbosgx.ext4.gz > venus.ext4
mkdir -p rootfs
# rdump runs as an unprivileged user: ownership of the dumped files cannot be restored (harmless)
debugfs -R "rdump / $W/extract/rootfs" venus.ext4 >> "$W/logs/extract.log" 2>&1 || true
echo "extracted: $(find rootfs | wc -l) paths; image $(stat -c %s venus.ext4) bytes"
