#!/bin/bash
# Run on Tsinghua. From the client:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-08/out/commands.sh'
# Append "all" to run all three trials in order. Default replays helper + final board.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B02-08
set -eu
export LAB="$PWD" W="$PWD/_work" O="$PWD/out" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" PYTHONNOUSERSITE=1
umask 077
ulimit -c 0

MODE=${1:-native}
case "$MODE" in native|all) ;; *) echo 'usage: commands.sh [native|all]' >&2; exit 2;; esac
# Do not overwrite the original run or an existing scratch tree.
SRC="$O"
sha256sum -c "$SRC/sample.sha256"
mkdir "$W" || exit 1
mkdir "$W/tmp" "$W/cache"
O=$(mktemp -d "$SRC/replay-XXXXXXXX")
export O
echo "Replay output $O"
cp "$SRC"/*.py "$SRC"/*.sh "$SRC"/rc{S,}.local "$O/"
# The original command (including the exact out paths) was:
# cd ~/IotAgentQemu
# ~/.conda/envs/iotverify/bin/python ~/lab_runs/B02-08/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json ~/lab_runs/B02-08/out/boot.json > ~/lab_runs/B02-08/out/boot.log 2>&1
# On replay only the result paths move to the fresh output directory.
cleanup_on_exit() (
set -e
# Confirm all owned VMs exited. Leave other users' command lines out of the report.
{
    date -Is
    echo '$ pgrep -a qemu-system   # only B02-08 command lines below'
    (pgrep -a qemu-system || :) | awk -v lab="$LAB/" 'index($0,lab){print;owned++} END{print "B02-08 matches:",owned+0,"; other QEMU processes left alone:",NR-owned; if(owned) exit 1}'
    sha256sum -c "$O/sample.sha256"
} > "$O/cleanup.txt" 2>&1
[ "$W" = "$HOME/lab_runs/B02-08/_work" ] && [ -d "$W" ] && [ ! -L "$W" ] || exit 1
find "$W" -type d -exec chmod u+rwx {} +
rm -rf -- "$W"
test ! -e "$W"
echo '_work removed' >> "$O/cleanup.txt"
sha256sum -c "$O/sample.sha256" >> "$O/cleanup.txt"

)
trap 'cleanup_on_exit' EXIT
sha256sum sample.fw > "$O/sample.sha256"
(pgrep -a qemu-system || :) | awk -v lab="$LAB/" 'index($0,lab){print;owned++} END{print "B02-08 matches:",owned+0,"; others:",NR-owned; if(owned) exit 1}' > "$O/qemu-before.txt"
cat emu_boot_probe.py > /dev/null
cpio -itv --quiet < sample.fw > "$O/outer.txt"
(cd "$W" && cpio -idmv --no-absolute-filenames --no-preserve-owner < "$LAB/sample.fw") > "$O/extract.log" 2>&1
gzip -dc "$W/venus-image-cerbosgx.ext4.gz" > "$W/venus.ext4"
mkdir "$W/rootfs"
debugfs -R "rdump / $W/rootfs" "$W/venus.ext4" >> "$O/extract.log" 2>&1
(
file sample.fw "$W"/{u-boot-sunxi-with-spl.bin,venus.ext4,venus-image-cerbosgx.ext4.gz}
cat "$O/sample.sha256" "$O/outer.txt" "$W/sw-description"
cd "$W/rootfs"
ls -l sbin/init bin/{sh,busybox} boot/
file boot/* 
for p in bin/busybox.nosuid sbin/init.sysvinit bin/bash.bash usr/sbin/hiawatha usr/sbin/php-fpm usr/bin/swupdate usr/bin/dbus-daemon usr/sbin/connmand; do
  echo "=== $p ==="
  file "$p"
  readelf -h "$p"
  readelf -A "$p"
done
echo '=== rootfs listing (debugfs rdump, paths relative to /, mode type size path TAB symlink target) ==='
LC_ALL=C find . -printf '%M %y %s %p\t%l\n' | LC_ALL=C sort -k4
) > "$O/layout.txt" 2>&1

(
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B02-08/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -e "$O/boot.json" ] && python -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
  echo 'Copied stdout JSON from boot.log after helper early return' > "$O/boot.json.source"
fi
)

cat "$O/boot.log"
(
  date -Is
  uname -srm
  python --version
  qemu-system-arm --version
  cpio --version | head -1
  debugfs -V
  curl --version | head -1
  sha256sum emu_boot_probe.py "$W"/rootfs/boot/zImage-* "$W"/rootfs/boot/*.dtb "$HOME"/datasets/kernels/arm_virt/vmlinuz-*
) > "$O/environment.txt" 2>&1
(
  cd "$W/rootfs"
  for f in etc/venus/machine opt/victronenergy/version etc/inittab etc/fstab etc/init.d/custom-rc-early.sh etc/init.d/custom-rc-late.sh etc/init.d/swupdate etc/init.d/scan-versions.sh opt/victronenergy/swupdate-scripts/{machine,scan-versions}.sh; do
    echo "=== $f ==="
    cat "$f"
  done
  echo '=== Active Hiawatha settings ==='
  grep -v -E '^\s*(#|$)' etc/hiawatha/hiawatha.conf
  cat etc/hiawatha/sites-enabled/*
  ls -l etc/rc{S,5}.d
) > "$O/firmware-config.txt" 2>&1

python - <<'PY'
import os,zlib
from pathlib import Path
b=(Path(os.environ['W'])/'rootfs/boot/zImage').read_bytes()
d=zlib.decompress(b[b.index(b'\x1f\x8b\x08\x00'):],31)
(Path(os.environ['O'])/'config-venus').write_bytes(zlib.decompress(d[d.index(b'IKCFG_ST')+8:],31))
PY

if [ "$MODE" = all ]; then
  # Full userspace in virt/ramfs, followed by first H3 disk trial.
7z l -slt "$W/venus.ext4" > "$W/metadata" || test "$?" -eq 1
python "$O/mkram.py" > "$O/ramfs.log" 2>&1

  python "$O/run.py" > "$O/virt-run.log" 2>&1
printf 'info mtree\nquit\n' | timeout 10s qemu-system-arm -M orangepi-pc -m 1G -display none -serial none -monitor stdio -nic none -S > "$O/h3-machine.log" 2>&1

  bash "$O/build-card.sh" > "$O/card.log" 2>&1
  python "$O/h3.py"
  python "$O/run-board.py" h3-1 > "$O/h3-1-run.log" 2>&1
fi
# Final: vendor kernel, fresh data, both ext4 slots compared, no init override.
bash "$O/final-card.sh" > "$O/final-card.log" 2>&1
python "$O/h3-final.py"
python "$O/run-final.py" > "$O/native-run.log" 2>&1

cat "$O/native-run.log"
python "$O/verify.py" | tee "$O/verification.txt"
