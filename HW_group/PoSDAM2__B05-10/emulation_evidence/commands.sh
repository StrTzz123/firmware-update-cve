#!/usr/bin/env bash
# Run on Tsinghua. Replays this exact input's extraction, profile check and boot test.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B05-10"
base=$PWD
out=$base/out
work=$base/_work
py=$HOME/.conda/envs/iotverify/bin/python
kernel=$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp
export PYTHONDONTWRITEBYTECODE=1
[[ -f sample.fw && ! -L sample.fw && -d out && ! -L out ]]
sha256sum -c "$out/sample.sha256"
mkdir "$work" || { echo '_work exists. Refusing to reuse a pre-existing tree.' >&2; exit 1; }
vm_pid=
cleanup() {
  if [[ -n "$vm_pid" ]]; then
    kill -TERM "$vm_pid" 2>/dev/null || :
    wait "$vm_pid" || :
  fi
  cd "$base"
  { date -Is; sha256sum -c "$out/sample.sha256"; } >> "$out/cleanup.log"
  rm -rf -- "$work"
  [[ ! -e "$work" ]] && echo 'Removed _work' >> "$out/cleanup.log"
  (pgrep -a qemu-system || :) | grep -F -e 'B05-10-initrd' -e "$base/" >"$out/qemu-after.txt" || :
  echo "QEMU matches for this run after cleanup: $(wc -l < "$out/qemu-after.txt")" >> "$out/cleanup.log"
}
trap cleanup EXIT
trap 'exit 130' HUP INT TERM
export TMPDIR=$work/tmp XDG_CONFIG_HOME=$work/config XDG_CACHE_HOME=$work/cache
export GOCACHE=$work/gocache GOTELEMETRY=off
rootfs=$work/extracted
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$rootfs"
: > "$out/cleanup.log"
(pgrep -a qemu-system || :) | grep -F -e 'B05-10-initrd' -e "$base/" > "$out/qemu-before.txt" || :
[[ ! -s "$out/qemu-before.txt" ]] || exit 2
run() {
  printf '\n$ '; printf '%q ' "$@"; printf '\n'
  local rc=0
  "$@" || rc=$?
  printf '[exit %s]\n' "$rc"
}
"$py" emu_boot_probe.py --help >"$out/probe-help.txt" 2>&1
{
  date -Is
  pwd
  uname -sm
  run sha256sum sample.fw emu_boot_probe.py
  run stat --printf='%n %s bytes\n' sample.fw
  run file -k sample.fw
  run readelf -h sample.fw
  run binwalk -e -C "$rootfs" sample.fw
  run 7z l sample.fw
  run unsquashfs -s sample.fw
  run blkid -p sample.fw
  run qemu-img info -U sample.fw
  run binwalk -g 2 sample.fw
  run binwalk -g 4 sample.fw
  run binwalk -EN sample.fw
  run "$py" "$out/check_streams.py" sample.fw
  echo '--- binwalk extraction output (type size relative-path link-target) ---'
  find "$rootfs" -mindepth 1 -printf '%y %s %P %l\n' | LC_ALL=C sort
  echo "Regular files extracted: $(find "$rootfs" -type f -printf . | wc -c)"
  while IFS= read -r -d '' f; do
    run file "$f"
    if file -b "$f" | grep -q '^ELF'; then run readelf -h "$f"; fi
  done < <(find "$rootfs" -type f -print0)
  echo '--- Reference Linux kernel (external, not from sample.fw) ---'
  run file "$kernel"
  run sha256sum "$kernel"
  run qemu-system-arm --version
} > "$out/layout.txt" 2>&1
# Only replay the empty extraction case. Reassess the root directory if the extractor changes.
[[ -z "$(find "$rootfs" -mindepth 1 -print -quit)" ]] || { echo 'Nonempty extraction, re-evaluate rootfs before boot.' >&2; exit 3; }
rc=0
(
  cd "$HOME/IotAgentQemu"
  "$py" "$base/emu_boot_probe.py" --rootfs "$rootfs" --probe "GET /" --json "$out/boot.json"
) >"$out/boot.log" 2>&1 || rc=$?
printf 'probe_exit=%d\n' "$rc" >"$out/status.txt"
cat "$out/boot.log"
# Early exits print JSON to stdout and skip the utility's --json writer.
if [[ "$rc" == 1 ]] && "$py" -c 'import json,sys; assert json.load(open(sys.argv[1]))["outcome"] == "UnsupportedArch"' "$out/boot.log"; then
  cp "$out/boot.log" "$out/boot.json"
  echo 'boot.json=verbatim copy of early exit stdout (boot.log)' >>"$out/status.txt"
else
  echo 'Profile outcome changed. Reassess before proceeding.' >&2
  exit 4
fi
# Check the unmodified blob as a possible initramfs. No guest networking or host disks.
vm=(qemu-system-arm -name B05-10-initrd -machine virt,highmem=off -cpu cortex-a15
    -accel tcg -smp 1 -m 512 -nodefaults -no-user-config -no-reboot -display none
    -monitor none -nic none -serial stdio -kernel "$kernel" -initrd "$base/sample.fw"
    -append 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=7 panic=-1')
printf '%q ' "${vm[@]}" >"$out/qemu-command.txt"
echo >>"$out/qemu-command.txt"
date -Is >>"$out/status.txt"
timeout --kill-after=5s 45s "${vm[@]}" </dev/null >"$out/console.log" 2>&1 &
vm_pid=$!
rc=0
wait "$vm_pid" || rc=$?
vm_pid=
printf 'qemu_timeout_wrapper_exit=%d\n' "$rc" >>"$out/status.txt"
date -Is >>"$out/status.txt"
grep -E -i 'Linux version|initramfs|initrd|VFS:|panic|/init as init process' "$out/console.log" || :
sha256sum -c "$out/sample.sha256"

# Additional checks on the same sample, with no VM running.
bash "$out/disk-check.sh"
bash "$out/arch-check.sh"
if [[ "${RUN_UNBLOB:-1}" == 1 ]]; then
  bash "$out/unblob-check.sh"
fi
