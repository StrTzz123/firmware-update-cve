#!/usr/bin/env bash
# Run on Tsinghua, e.g. ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-25/out/commands.sh'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-25"
base=$PWD
out=$base/out
work=$base/_work
py=$HOME/.conda/envs/iotverify/bin/python
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$work/tmp XDG_CACHE_HOME=$work/cache XDG_CONFIG_HOME=$work/config
export HISTFILE=/dev/null
umask 077
mkdir -p "$out"
# Keep the initial evidence untouched on later runs.
if [[ -e "$out/started.txt" ]]; then
  out=$(mktemp -d "$base/out/replay-XXXXXXXX")
fi
export B09_LOGDIR="$out"
echo "Log directory: $out"
mkdir "$work"
finish_run() {
  local rc=$?
  trap - EXIT
  set +e
  cd "$base" || exit 1
  pgrep -a qemu-system | awk 'index($0,"B09-25-")' > "$out/qemu.final.txt"
  if [[ -s "$out/qemu.final.txt" ]]; then
    echo "A B09-25 VM still exists. Retaining temporary files." >&2
    exit 1
  fi
  rm -rf -- "$work"
  {
    date -Is
    sha256sum -c "$out/sample.sha256" || rc=1
    if [[ -e "$work" ]]; then rc=1; else echo '_work removed'; fi
    echo 'pgrep -a qemu-system | grep B09-25- : 0 matches'
  } > "$out/cleanup.txt" 2>&1
  exit "$rc"
}
trap finish_run EXIT
mkdir "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
ulimit -c 0
date -Is > "$out/started.txt"
sha256sum sample.fw > "$out/sample.sha256"
pgrep -a qemu-system | awk 'index($0,"B09-25-")' > "$out/qemu.before.txt" || :
"$py" emu_boot_probe.py --help > "$out/help.txt" 2>&1
unzip -q sample.fw -d "$work/fw"
{
  file sample.fw
  cat "$out/sample.sha256"
  unzip -l sample.fw
  ( cd "$work"/fw/SNR-* && cat README_first.txt && echo && md5sum -c MD5SUMS )
  for f in "$work"/fw/*/*.img; do
    file "$f"
    sha256sum "$f"
    od -Ax -tx1z -N256 "$f"
    HOME=$work binwalk "$f"
  done
} > "$out/layout.txt" 2>&1
"$py" out/unpack.py >> "$out/layout.txt" 2>&1
for rev in R1 R2; do
  dest=$out
  if [[ "$rev" == R2 ]]; then dest=$out/R2; mkdir -p "$dest"; fi
  rc=0
  ( cd "$HOME/IotAgentQemu" && "$py" "$base/emu_boot_probe.py" --rootfs "$work/$rev/rootfs" --probe "GET /" --json "$dest/boot.json" ) > "$dest/boot.log" 2>&1 || rc=$?
  echo "$rc" > "$dest/boot.exit"
  # The helper only writes its --json file on a full run. Preserve early JSON stdout verbatim.
  if [[ ! -s "$dest/boot.json" ]] && "$py" -m json.tool "$dest/boot.log" >/dev/null 2>&1; then cp "$dest/boot.log" "$dest/boot.json"; fi
done
for rev in R1 R2; do
    "$py" out/boot-vm.py "$rev" original
done
# Reuse the locally built ARM BE8 kernel. To rebuild, set REBUILD_KERNEL=1.
if [[ ! -s out/virt-be.zImage || "${REBUILD_KERNEL:-0}" == 1 ]]; then
    bash out/prepare-kernel.sh > "$out/kernel-prepare.log" 2>&1
    bash out/build-kernel.sh > "$out/kernel-build.log" 2>&1
    export B09_KERNEL_DIR="$out"
    sha256sum "$out/virt-be.zImage" > "$out/virt-be.sha256"
else
    export B09_KERNEL_DIR="$base/out"
    sha256sum -c out/virt-be.sha256
fi
bash out/describe.sh
for rev in R1 R2; do
    "$py" out/boot-vm.py "$rev" baseline
done
bash out/add-observer.sh > "$out/initramfs.sha256"
for rev in R1 R2; do
    "$py" out/boot-vm.py "$rev" observe
done
"$py" out/summarize.py > "$out/summary.json"
