#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-02"
B=$PWD
stage=$B/_work/stage
mkdir -p "$stage"
tar --no-same-owner --no-same-permissions -xf _work/payload -C "$stage"
mkdir -p "$stage"/{lab,dev/pts,flashdisk/config,flashdisk/oem}
cp _work/bb/bin/busybox "$stage/lab/busybox"
cp _work/serial "$stage/lab/serial"
cp out/guest-init.sh "$stage/lab/start"
chmod 755 "$stage/lab/start"
ln -sfn flashdisk/config "$stage/config"
ln -sfn flashdisk/oem "$stage/oem"
touch "$stage/flashdisk/config/!config"
sed -i '/^tmpfs[[:space:]]*\/tmp[[:space:]]/s/size=2M/size=16M/' "$stage/etc/fstab"
sed -i '/[[:space:]]mtd1$/cL  root  root  /lab/mtd1  mtd1' "$stage/etc/devices"
sed -i '/[[:space:]]rtc$/cL  root  root  /lab/rtc  rtc' "$stage/etc/devices"
"$HOME/.conda/envs/iotverify/bin/python" out/model.py
cd "$stage"
find . -print0 | sort -z | cpio --quiet --null -o -H newc --owner=0:0 | gzip -1n > "$B/_work/ramfs.gz"
