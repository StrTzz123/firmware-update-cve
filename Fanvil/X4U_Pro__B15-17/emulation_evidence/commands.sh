#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-17/out/commands.sh'
# Optional --native runs just the final stock-userspace experiment after extraction.
# The original run used out/ directly. Replays write separate logs below out/.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B15-17
BASE="$PWD"
umask 077
[[ $# -eq 0 || ( $# -eq 1 && "${1:-}" == --native ) ]] || exit 2
mkdir _work || { echo 'Existing _work: leaving it untouched.' >&2; exit 1; }
B15_RESULTS="$(mktemp -d "$BASE/out/replay-XXXXXXXX")"
export B15_RESULTS
R="$B15_RESULTS"
echo "Output directory: $R"
cleanup_run() {
  cd "$BASE" || return 1
  pgrep -a qemu-system >"$R/qemu_final.txt" || true
  if grep -Fq "$BASE/_work/" "$R/qemu_final.txt"; then
    echo 'VM still in this workspace. Preserving its inputs.' >&2
    return 1
  fi
  rm -rf -- "$BASE/_work"
  sha256sum -c out/sample.sha256 >"$R/integrity.txt"
  date -Is >"$R/end.txt"
}
trap cleanup_run EXIT
mkdir -p _work/{tmp,cache,home}
export TMPDIR="$BASE/_work/tmp" XDG_CACHE_HOME="$BASE/_work/cache" XDG_CONFIG_HOME="$BASE/_work/home/.config" PYTHONDONTWRITEBYTECODE=1
sha256sum -c out/sample.sha256
date -Is >"$R"/start.txt
sha256sum sample.fw >"$R"/sample.sha256
pgrep -a qemu-system >"$R"/qemu_before.txt || true
{ file sample.fw; od -Ax -tx1z -N256 sample.fw; HOME="$BASE/_work/home" binwalk sample.fw; } >"$R"/scan.txt 2>&1
for part in rootfs:2404564 part2:23720148 part3:30773780; do
  target="_work/${part%:*}"
  offset=${part#*:}
  unsquashfs -ll -o "$offset" sample.fw >"$R/${part%:*}.list"
  rc=0
  unsquashfs -no-progress -p 2 -o "$offset" -d "$target" sample.fw >"$R/${part%:*}.unpack.log" 2>&1 || rc=$?
  printf 'extraction status %s\n' "$rc" >>"$R/${part%:*}.unpack.log"
  [[ "$rc" == 0 ]] || exit "$rc"
  tail -15 "$R/${part%:*}.unpack.log"
done
{
  cat "$R/sample.sha256" "$R/scan.txt"
  for part in rootfs part2 part3; do
    printf '\n===== %s =====\n' "$part"
    cat "$R/$part.list"
  done
  cd _work/rootfs
  ls -l sbin/init usr/sbin/httpd
  for f in bin/busybox usr/sbin/XGUI bin/post bin/xprop_srv webroot/cgi-bin/{webconfig,ota-upgrade-cgi} ../part2/config_tool; do
    printf '\n===== %s =====\n' "$f"
    file "$f"
    readelf -h "$f"
    readelf -l "$f" | grep interpreter || :
    readelf -A "$f" | grep -E 'Tag_CPU_arch:|Tag_ABI_VFP_args' || :
  done
} >"$R"/layout.txt
cd "$BASE"
{ date -Is; qemu-system-arm --version; ls -l ~/datasets/kernels/arm_virt/; file ~/datasets/kernels/arm_virt/vmlinuz-*; sha256sum emu_boot_probe.py ~/datasets/kernels/arm_virt/vmlinuz-*; } >"$R"/environment.txt
grep -F 'ELF 32' "$R/layout.txt"
# First boot as requested. The original command used --json ~/lab_runs/B15-17/out/boot.json
# and redirected stdout and stderr to ~/lab_runs/B15-17/out/boot.log.
if [[ ${1:-} != --native ]]; then
export GOCACHE="$BASE/_work/cache/go-build" GOPATH="$BASE/_work/go" GOMODCACHE="$BASE/_work/go/pkg/mod" GOTELEMETRY=off
export XDG_DATA_HOME="$BASE/_work/home/.local/share" XDG_STATE_HOME="$BASE/_work/home/.local/state"
export GOMAXPROCS=4
rc=0
(
  cd ~/IotAgentQemu || exit
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B15-17/emu_boot_probe.py --rootfs "$BASE/_work/rootfs" --probe "GET /" --json "$R/boot.json" > "$R/boot.log" 2>&1
) || rc=$?
echo "$rc" >"$R"/boot.exit
pgrep -a qemu-system >"$R"/qemu_after_probe.txt || true
cat "$R/boot.log"
if grep -Fq "$BASE/_work/" "$R/qemu_after_probe.txt"; then exit 1; fi
fi
bash out/build.sh >"$R/build.log" 2>&1
if [[ ${1:-} != --native ]]; then
    python -u out/run_virt.py >"$R/run.log" 2>&1
    python out/check_http.py >"$R/http_checks.txt"
    mkdir "$R/fb_v1" "$R/framebuffer"
    bash out/framebuffer.sh --v1 >"$R/fb_v1/run.log" 2>&1
    bash out/framebuffer.sh >"$R/framebuffer/run.log" 2>&1
fi
mkdir "$R/native"
bash out/framebuffer.sh --long >"$R/native/run.log" 2>&1
python out/check_native.py >"$R/native/checks.txt"
cat "$R/native/run.log"
