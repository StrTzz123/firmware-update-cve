#!/usr/bin/env bash
# B12-24 CVE report: scratch preparation (read-only on the firmware sample).
# 1) verify sample sha256  2) xz -> MBR disk image  3) slice FAT boot + ext4 root
# 4) dump the rootfs tree with debugfs (unprivileged)  5) fetch the generic
#    Debian riscv64 kernel + static busybox used for the full-system emulation.
set -eu -o pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
base=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Sipeed/NanoKVM_v2.5.4__B12-24
fw=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_12/sipeed/nanokvm-20261217-2.5.4.img.xz
w=$base/_work; r=$w/rootfs
export TMPDIR=$w/tmp XDG_CACHE_HOME=$w/cache LC_ALL=C
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
t0=$(date +%s)
log() { echo "[$(( $(date +%s) - t0 ))s] $*"; }

log "sha256 sample"
echo "ef0cb08086cb4e0cb03d73c69e7d53b94bbed74be061b55b13768f1916a0f057  $fw" | sha256sum -c -

log "xz -> disk.img"
xz -dc "$fw" | dd bs=1M iflag=fullblock conv=sparse status=none of="$w/disk.img"
dd if="$w/disk.img" of="$w/boot.fat" bs=1M skip=512B count=32 status=none
dd if="$w/disk.img" of="$w/root.img" bs=1M skip=33554944B count=1536 conv=sparse status=none
mkdir -p "$w/boot"
7z x -y -o"$w/boot" "$w/boot.fat" >"$w/boot-extract.log" 2>&1
log "boot partition extracted: $(ls "$w/boot" | tr '\n' ' ')"

log "debugfs rdump rootfs"
mkdir "$r"
debugfs -R "rdump / $r" "$w/root.img" >"$w/root-extract.log" 2>&1 || true
log "rootfs entries: $(find "$r" | wc -l)"

log "fetch generic riscv64 kernel + static busybox (Debian trixie, pinned sha256)"
mirror=https://mirrors.tuna.tsinghua.edu.cn/debian
getdeb() {
    local name=$1 filename=$2 digest=$3
    curl -q -fsSL --retry 2 --max-time 240 "$mirror/$filename" -o "$w/$name.deb"
    echo "$digest  _work/$name.deb" | sha256sum -c -
    dpkg-deb -x "$w/$name.deb" "$w/$name"
}
getdeb bbstatic pool/main/b/busybox/busybox-static_1.37.0-6+b9_riscv64.deb 4add476d2b185c5b487c285b38d790f0881a7e4a8e2ddde835f917e770eb8633
getdeb linux pool/main/l/linux/linux-image-6.12.117+deb13-riscv64_6.12.117-1_riscv64.deb f5d9424b6f6a4518197202effc7e8eeaa90f8d73466c2dba2470f6ea7fb4f55c
ls "$w"/linux/boot/
log "PREP_DONE"
