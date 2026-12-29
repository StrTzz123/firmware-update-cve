#!/usr/bin/env bash
# B05-05 - full-system PoC for the unsigned Epiphan Pearl Nano firmware update.
#
#   bash reproduce.sh [<original .bfrm> [<scratch dir>]]
#
# 1. unpack the original .bfrm (plain tar)                      -> <scratch>/pkg
# 2. kernel Image / DTB / built-in initramfs from image.ub      -> <scratch>/{Image,original.dtb,builtin.cpio}
# 3. craft control.bfrm + evil.bfrm                             -> <scratch>/poc   (make_poc.py)
# 4. SD card image (boot partition + raw rootfs.sfs)            -> <scratch>/sd.img (build.py)
# 5. boot once in qemu-system-aarch64 -M xlnx-zcu102, the guest-side hook runs the vendor
#    /sbin/up2date on both packages; both UARTs are captured   -> <scratch>/out/{console,guest}.log
#
# Needs: python3, tar, mkfs.ext4, qemu-system-aarch64, curl. One VM at a time; it is stopped at the end.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd)
FW=${1:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_05/epiphan/frm-4-24-7-PearlNano-261110_79698d4-X3.bfrm}
W=${2:-$R/_work}
PY=${PYTHON:-python3}
[ -f "$FW" ]
[ ! -e "$W" ] || { echo "scratch dir $W already exists, remove it first" >&2; exit 1; }
mkdir -p "$W/pkg" "$W/out"
trap 'cd /; pgrep -a qemu-system | grep -F -- "-name B05-05-poc" && echo "WARNING: B05-05-poc VM still running" || true' EXIT
echo "== sha256"; sha256sum "$FW"
( cd "$W/pkg" && tar --no-same-owner --no-same-permissions -xf "$FW" && md5sum -c md5sum )
export B05_WORK=$W B05_OUT=$W/out PYTHONDONTWRITEBYTECODE=1
"$PY" "$R/poc/emu/fit.py"            > "$W/out/fit.txt" 2>&1
"$PY" "$R/poc/emu/board.py" slow observe > "$W/out/board.txt" 2>&1
"$PY" "$R/poc/make_poc.py" "$W/pkg" "$W/poc" > "$W/out/poc-packages.log"
"$PY" "$R/poc/emu/build.py"          > "$W/out/sd.txt"
"$PY" "$R/poc/emu/run.py" "$W/out"   | tee "$W/out/run.stdout"
echo "== PoC transcript (UART1):"
tr -d '\r' < "$W/out/guest.log" | sed -n '/^@@POC-BEGIN/,/^@@POC-END/p'
