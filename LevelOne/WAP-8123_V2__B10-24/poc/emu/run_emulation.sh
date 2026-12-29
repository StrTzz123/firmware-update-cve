#!/usr/bin/env bash
# B10-24 - LevelOne WAP-8123 V2 (QSDK ar71xx, MIPS32 BE): full-system emulation + telnet PoC.
#
# usage (from anywhere):  bash poc/emu/run_emulation.sh [mac|nomac|all]     (default: all)
#       REUSE=1 skips steps 1-2 when _work/system.cpio.gz already exists (second stage).
#
# 1. extracts the vendor .zip into  <report_dir>/_work/  (must not exist yet),
# 2. packs the unmodified SquashFS tree into a newc initramfs plus a small lab overlay
#    (/lab/init, /lab/observe, board MAC data, PCnet drivers),
# 3. boots it with qemu-system-mips (Malta, Debian 4.19 mipseb kernel) and runs the PoC stages
#    through 127.0.0.1 host-forwarded ports (QEMU networking is restrict=on).
# Results: <report_dir>/_work/run/{mac,nomac}/*.log, observer.log, console.log, summary.json
set -eu -o pipefail
export PATH="$HOME/.conda/envs/iotverify/bin:$PATH"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RD="$(cd "$HERE/../.." && pwd)"
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_10/levelone/WAP-8123-V2-S-Build20230824175049-EN.zip
SHA=73b2cb5148c75b40d952a1883f17928c2dd2735081595afb022d7b9c0b579ebe
KERNEL=${KERNEL:-$HOME/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta}
STAGE="${1:-all}"
case "$STAGE" in mac|nomac|all) ;; *) echo "usage: $0 [mac|nomac|all]" >&2; exit 2;; esac
W="$RD/_work"; OUT="$W/run"; LAB="$W/lab"
umask 022
if [ "${REUSE:-0}" = 1 ]; then
  [ -s "$W/system.cpio.gz" ] || { echo "REUSE=1 but $W/system.cpio.gz is missing" >&2; exit 2; }
else
  [ -e "$W" ] && { echo "refusing to overwrite existing $W (delete it first)" >&2; exit 2; }
  mkdir -p "$W/pkg" "$LAB/root" "$OUT"
  cd "$W"
  echo "$SHA  $FW" | sha256sum -c -
  7z x -o"$W/pkg" "$FW" > "$OUT/unpack.log" 2>&1
  rc=0
  (umask 000; unsquashfs -no-progress -processors 4 -d "$W/rootfs" "$W/pkg/"*.ubin >> "$OUT/unpack.log" 2>&1) || rc=$?
  if [ "$rc" != 0 ]; then
    # exit 2 is expected: the unprivileged user cannot create dev/console (declared in the cpio)
    [ "$rc" = 2 ] && command grep -q 'dev/console' "$OUT/unpack.log" && [ -x "$W/rootfs/sbin/init" ] || {
      echo "unsquashfs failed rc=$rc"; tail -5 "$OUT/unpack.log"; exit 1; }
  fi
  [ -x "$W/rootfs/sbin/init" ] || { echo "rootfs not extracted"; exit 1; }
  echo "rootfs: $(find "$W/rootfs" -type f | wc -l) files"
  # lab overlay: guest init, observer, board MAC data for the virtual NIC (as in the Codex record)
  install -m 755 "$HERE/guest-init.sh" "$LAB/root/init"
  install -m 755 "$HERE/observer.sh" "$LAB/root/observe"
  python3 -I -B -c "
from pathlib import Path
macs = b''.join(bytes.fromhex('5254001024') + bytes([i]) for i in (1, 2))
Path('$LAB/root/board-mac.bin').write_bytes(macs.ljust(65536, b'\0'))"
  python3 -I -B "$HERE/mkinitramfs.py" "$W" "$LAB/root" "$W/system.cpio.gz" "$(dirname "$KERNEL")" | tee "$OUT/pack.log"
fi
stages="$STAGE"; [ "$STAGE" = all ] && stages="mac nomac"
for s in $stages; do
  python3 -I -B "$HERE/poc_vm.py" --work "$W" --out "$OUT" --stage "$s" --kernel "$KERNEL" 2>&1 | tee "$OUT/$s.run.log"
done
echo "--- own qemu processes left: $(pgrep -a qemu-system | command grep -c -- '-name B10-24-' || true)"
