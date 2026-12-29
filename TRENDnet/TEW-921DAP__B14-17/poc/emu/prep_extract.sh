#!/usr/bin/env bash
# Preparation step 1 of the full-system PoC (see ../README.md): read-only unpack of the vendor archive into
# report_dir/_work. The script lives in poc/emu and only receives paths; nothing in the vendor tree is modified.
# usage: bash prep_extract.sh    (needs 7z, ubireader_display_info/ubireader_extract_images, unsquashfs on PATH)
set -uo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
R=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/TRENDnet/TEW-921DAP__B14-17
W=$R/_work
mkdir -p "$W/archive" "$W/tmp" "$W/home"
export TMPDIR=$W/tmp HOME=$W/home PYTHONDONTWRITEBYTECODE=1
FW="/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_14/trendnet/FW_TEW-921DAP_v1(2.17B02).zip"
7z x -o"$W/archive" "$FW" > "$W/extract.log" 2>&1
echo "7z exit=$?" >> "$W/extract.log"
F=$W/archive/TEW921DAP_FW2.17B02.bin
ls -la "$W/archive" >> "$W/extract.log"
sha256sum "$F" >> "$W/extract.log"
dd if="$F" of="$W/flash.ubi" bs=131072 iflag=skip_bytes skip=2136 count=260 status=none
ubireader_display_info "$W/flash.ubi" > "$W/ubi.log" 2>&1
ubireader_extract_images -o "$W/volumes" "$W/flash.ubi" >> "$W/extract.log" 2>&1
for v in ubi_rootfs wifi_fw; do
    d=$v; [ "$v" = ubi_rootfs ] && d=rootfs
    unsquashfs -no-progress -processors 2 -d "$W/$d" "$W"/volumes/*/*_vol-"$v".ubifs >> "$W/extract.log" 2>&1
    echo "unsquashfs $v exit=$?" >> "$W/extract.log"
done
mkdir -p "$W/images" && ln -f "$F" "$W/images/official.bin"      # vendor image, unmodified
echo EXTRACT_DONE >> "$W/extract.log"
