#!/usr/bin/env bash
# Run on Tsinghua. Replays the successful environment by default.
# Pass --all for the initial helper and the earlier boot attempts as well.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B14-08
ROOT=$PWD
export ROOT
case "${1:-}" in ''|--all) ;; *) echo 'usage: bash out/commands.sh [--all]' >&2; exit 2;; esac
sha256sum -c out/sample.sha256
if pgrep -a qemu-system | grep -F "$ROOT/_work/"; then exit 16; fi
mkdir "$ROOT/_work" # fail closed if an existing workspace is present
REPORT=$(mktemp -d "$ROOT/out/replay.XXXXXXXX")
cleanup() {
 cd "$ROOT"
 if pgrep -a qemu-system | grep -F "$ROOT/_work/" > "$REPORT/remaining.txt"; then
  echo 'A lab VM is still running. Keeping the work tree for investigation.' >&2
  return 1
 fi
 rm -rf -- "$ROOT/_work"
 sha256sum -c out/sample.sha256
 echo "$REPORT"
}
trap cleanup EXIT
mkdir "$ROOT/_work/replay"; cd "$ROOT/_work/replay"
export LAB=$PWD
ln -s "$ROOT/sample.fw" sample.fw
ln -s "$REPORT" out
cp "$ROOT/out/"*.py "$ROOT/out/"*.sh "$REPORT/"
export TMPDIR=$LAB/_work/tmp XDG_CACHE_HOME=$LAB/_work/cache PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
mkdir -p _work/{tmp,cache,zip,rootfs,defaults}
{
 date -u; hostname; uname -a; file -L sample.fw; sha256sum sample.fw; 7z l sample.fw
 7z x -o_work/zip sample.fw
 fw=( _work/zip/* )
 file "${fw[0]}"; od -Ax -tx1z -N 192 "${fw[0]}"; HOME=$LAB/_work binwalk "${fw[0]}"
 python out/parts.py
 file _work/{zImage,ramdisk,usr.sqfs,extra}
 # The partition starts 2048 bytes before the superblock.
 unsquashfs -s _work/usr.sqfs || :
 unsquashfs -o 2048 -s _work/usr.sqfs
 unsquashfs -processors 3 -no-progress -o 2048 -d _work/sq _work/usr.sqfs
} > out/layout.txt 2>&1
debugfs -R 'rdump / _work/rootfs' _work/ramdisk >out/rdump.log 2>&1
tar -xf _work/extra --no-same-owner -C _work/defaults
bash out/layout.sh
python out/reference.py >out/reference.txt
if [[ "${1:-}" == --all ]]; then
 bash out/probe.sh &
 helper=$!
 while kill -0 "$helper" 2>/dev/null; do
  pgrep -a qemu-system | grep -F "$LAB/_work/" >_work/current || :
  if [[ -s _work/current ]]; then cp _work/current out/harness_process.txt; fi
  sleep 1
 done
 wait "$helper"
 if pgrep -a qemu-system | grep -F "$LAB/_work/"; then exit 16; fi
fi
bash out/restore.sh >out/restore.log 2>&1
if [[ "${1:-}" == --all ]]; then bash out/vendor.sh; fi
bash out/base.sh >out/base.log 2>&1
if [[ "${1:-}" == --all ]]; then python -u out/run.py original 90 >out/original.log 2>&1; fi
python -u out/run.py virt 155 >out/virt.log 2>&1
python out/collect.py virt
