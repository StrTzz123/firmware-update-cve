#!/usr/bin/env bash
# Full-system PoC run for LevelOne WAC-2000 (B11-25).
#   bash run_emulation.sh <firmware.zip> <out_dir> [scratch_dir]
# Needs: qemu-system-mipsel, cpio, ~/datasets/kernels/{vmlinux-4.19.0-21-4kc-malta,malta_419_modules},
#        ~/FirmwareUpdateAudit/tools/emu (emu_boot_probe.py only for the Level-1 probe).
# Writes only inside <out_dir> and <scratch_dir> (default: <out_dir>/_work).
set -euo pipefail
FW=$(realpath "$1"); O=$(mkdir -p "$2" && realpath "$2")
HERE=$(cd "$(dirname "$0")" && pwd)
W=${3:-$O/_work}
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p "$W/rootfs" "$W/poc"
export W O PYTHONDONTWRITEBYTECODE=1
cleanup() {
    if [ -f "$W/vm.pid" ] && kill -0 "$(cat "$W/vm.pid")" 2>/dev/null; then kill -TERM "$(cat "$W/vm.pid")" || true; fi
    pgrep -a qemu-system | grep -F -- "WAC-2000__B11-25" || echo "no qemu-system process of this job left"
}
trap cleanup EXIT
cd "$W"
sha256sum "$FW"
# 1) unpack with the Python standard library only (ZIP -> QQ header -> LZMA kernel -> embedded LZMA CPIO)
python3 -I "$HERE/unpack.py" "$FW" "$W"
( cd rootfs && cpio --no-absolute-filenames --no-preserve-owner -idm --quiet < ../vendor.cpio 2>&1 | grep -v 'not created' || true )
sha256sum rootfs/bin/sysupgrade rootfs/html/cgi-bin/parentcgi rootfs/etc_ro/rcS rootfs/etc_ro/defconfig/def_misc.conf
# 2) attacker-modified images: MD5 recomputed (should be flashed) and MD5 left as is (should be rejected)
python3 -I "$HERE/../make_poc_image.py" "$W/WAC-2000-V1-Build20230426144318-EN.ubin" "$W/poc/poc_accepted.bin"
python3 -I "$HERE/../make_poc_image.py" "$W/WAC-2000-V1-Build20230426144318-EN.ubin" "$W/poc/poc_badmd5.bin" --keep-md5
# 3) Level 2: the vendor /bin/sysupgrade itself under qemu-mipsel (no flash on the host -> write fails)
# (sysupgrade deletes the image file it is given: run it on scratch copies)
mkdir -p poc/l2copy && cp WAC-2000-V1-Build20230426144318-EN.ubin poc/poc_accepted.bin poc/poc_badmd5.bin poc/l2copy/
for img in WAC-2000-V1-Build20230426144318-EN.ubin poc_accepted.bin poc_badmd5.bin; do
    echo "### qemu-mipsel -L rootfs rootfs/bin/sysupgrade poc/l2copy/$img"
    qemu-mipsel -L rootfs rootfs/bin/sysupgrade "poc/l2copy/$img"; echo "exit=$?"
done > "$O/level2_sysupgrade.txt" 2>&1
# 4) Level 1: boot and run the HTTP PoC
python3 "$HERE/pack.py"
mkdir -p "$O/level1"
O="$O/level1" python3 "$HERE/run_poc.py" > "$O/level1/driver.log" 2>&1 || true
# guest console from the moment the observer is armed, kernel log lines and rcS hardware noise removed
tr -d '\r' < "$O/level1/console.log" | awk '/\+\+\+ POCWATCH armed/{p=1} p' \
    | grep -v -E '^\[ +[0-9.]+\] |^echo: write error|^/etc_ro/rcS: line|^ifconfig: ioctl|^iptables |^brctl: |^vconfig: |^route: |^switch reg|^ioctl: |^killall: |current affinity|^taskset:|^insmod: |^config-tool|^sh: can.t create|^starting pid' \
    > "$O/level1/console_poc.txt" || true
python3 -I "$HERE/summarize.py" "$O/level1/result.json" > "$O/level1/summary.txt"
ls -la "$O" "$O/level1"
