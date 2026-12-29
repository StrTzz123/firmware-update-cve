#!/usr/bin/env bash
# On Tsinghua. Replays put evidence under a fresh out/replay-* directory.
set -euo pipefail
umask 022
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-10"
export BASE=$PWD LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export TMPDIR=$BASE/_work/tmp XDG_CACHE_HOME=$BASE/_work/cache XDG_CONFIG_HOME=$BASE/_work/cfg
PKG=_work/WeOS-5.8.2/WeOS-5.8.2.pkg
export OUT="$BASE/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir -m 700 "$OUT"
echo "Output directory $OUT"
echo '1f45db4d4328ad212dae31910bd1bef40412cdff157e5c30d0208175f3f87d04  sample.fw' | sha256sum -c -
mkdir -m 700 _work
cleanup() {
  cd "$BASE"
  [[ "$BASE" == "$HOME/lab_runs/B10-10" && -d "$BASE/_work" && ! -L "$BASE/_work" ]] || return 1
  rm -rf -- "$BASE/_work"
  sha256sum sample.fw >"$OUT/sample-after.sha256"
  (pgrep -a qemu-system || true) | awk -v root="$BASE/" 'index($0,root) || /-name B10-10-/{ print }' >"$OUT/qemu-after.txt"
}
trap cleanup EXIT
mkdir _work/{tmp,cache,cfg}
unzip -oq sample.fw -d _work
binwalk "$PKG" >"$OUT/pkg-scan.log" 2>&1
ar p "$PKG" data.tar.gz | tar xzf - -C _work --no-same-owner
for board in Dagger Coronet; do
  img=( _work/upgrade/$board/Standard/WeOS* )
  unsquashfs -processors 3 -no-progress -d "_work/$board" "$img" >"$OUT/extract-$board.log" 2>&1
done
{
  date -Is
  sha256sum sample.fw emu_boot_probe.py
  file sample.fw "$PKG"
  (cd _work && md5sum -c WeOS-5.8.2/WeOS-5.8.2.pkg.md5)
  ar tv "$PKG"
  ar p "$PKG" control.tar.gz | tar tzvf -
  ar p "$PKG" control.tar.gz | tar xzf - ./control -O
  ar p "$PKG" data.tar.gz | tar tzvf -
  for board in Dagger Coronet; do
    img=( _work/upgrade/$board/Standard/WeOS* )
    echo "=== $board ==="
    file "$img"
    sha256sum "$img"
    (cd "_work/$board"
      file boot/zImage sbin/init
      for elf in bin/busybox sbin/finit sbin/probe sbin/bootagent sbin/confd sbin/setupd sbin/mongoose www/index.cgi bin/upgrade; do
        file "$elf"
        if readelf -h "$elf"; then readelf -l "$elf" | grep 'program interpreter' || :; fi
      done
    )
  done
  unzip -l sample.fw
  for img in _work/upgrade/*/Standard/WeOS*; do
    echo "=== $img ==="
    unsquashfs -lln "$img"
  done
} >"$OUT/layout.txt" 2>&1
(
  cd ~/IotAgentQemu
  ~/.conda/envs/iotverify/bin/python "$BASE/emu_boot_probe.py" --help >"$OUT/help.txt"
  for board in Dagger Coronet; do
    stem=boot
    if [[ $board == Coronet ]]; then stem=boot-coronet; fi
    rc=0
    ~/.conda/envs/iotverify/bin/python "$BASE/emu_boot_probe.py" --rootfs "$BASE/_work/$board" --probe "GET /" --json "$OUT/$stem.json" >"$OUT/$stem.log" 2>&1 || rc=$?
    echo "$rc" >"$OUT/$stem.exit"
    # The tool returns before writing --json for unsupported targets and NoWebDaemon.
    if [[ ! -e $OUT/$stem.json ]] && python -m json.tool "$OUT/$stem.log" >/dev/null; then
      cp "$OUT/$stem.log" "$OUT/$stem.json"
    fi
  done
)
{
  qemu-system-arm --version
  curl -V
  sha256sum _work/Dagger/boot/zImage "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
  file _work/Dagger/boot/5001-rfir-228-t28g/device-tree.dtb
  strings _work/Dagger/boot/5001-rfir-228-t28g/device-tree.dtb | sed -n '1,10p'
  python - <<'PY'
from pathlib import Path
import zlib, re
d=Path('_work/Dagger/boot/zImage').read_bytes()
k=zlib.decompress(d[d.index(b'\x1f\x8b\x08'):],31)
config=zlib.decompress(k[k.index(b'IKCFG_ST')+8:],31).decode()
print('Dagger /boot/zImage IKCONFIG (selection)')
for line in config.splitlines():
    if re.search('CONFIG_(VIRTIO|EXT[234]_FS|MTD_(PHYS|CMDLINE)|JFFS2_FS|VLAN_8021Q|SQUASHFS|HW_RANDOM|OVERLAY_FS|SERIAL_AMBA_PL011)',line):
        print(line)
PY
  echo '=== Dagger /etc/finit.conf and services ==='
  cat _work/Dagger/etc/finit.conf _work/Dagger/etc/finit.d/*.conf
  echo '=== Dagger /etc/fstab and preparefs ==='
  cat _work/Dagger/etc/fstab _work/Dagger/lib/finit/preparefs
  echo '=== Dagger /etc/default/factory-config.cfg (Web) ==='
  grep -A3 -E '"https?"' _work/Dagger/etc/default/factory-config.cfg
} >"$OUT/platform.txt" 2>&1

python out/dtb.py >"$OUT/partitions.txt"
bash out/mtdprep.sh >"$OUT/initramfs.log" 2>&1
python out/run_vm.py mtd full
python out/summary.py
# See README_run.md for the early attempts. Each attempt's qemu.cmd and curl*.cmd
# contain the arguments recorded for it. Only the successful MTD setup is repeated.

# Historical trial sequence, recorded here only. Original helper snapshots are in
# history/ and each trial directory contains the QEMU command and observed result.
# bash out/makecpio.sh
# python out/run_vm.py vendor
# python out/run_vm.py finit
# bash out/diskprep.sh observe-pci pci
# python out/run_vm.py disk pci
# bash out/diskprep.sh observe-pci disk
# python out/run_vm.py disk disk
# bash out/flashprep.sh
# python out/run_vm.py flash
# bash out/mtdprep.sh
# python out/run_vm.py mtd
# bash out/repack.sh mtd-trace
# python out/run_vm.py mtd check
# bash out/repack.sh mtd-boot
# python out/run_vm.py mtd full
# python out/summary.py
# Three clean replays used bash out/commands.sh, with the bootstrap contents
# described in README_run.md. The third used the current mtdprep.sh.
# After cleanup: python out/render_console.py
#                python out/verify_run.py > out/verification.txt
