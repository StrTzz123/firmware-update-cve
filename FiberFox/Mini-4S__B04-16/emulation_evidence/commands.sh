#!/usr/bin/env bash
# Run on the server. From the client use
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-16/out/commands.sh'
# Optional argument "native" replays just the normalized rootfs /init run (generic kernel).
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-16"
export BASE="$PWD" OUT="$PWD/out" W="$PWD/_work" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_RUNTIME_DIR="$W/runtime" PY="$HOME/.conda/envs/iotverify/bin/python"
umask 077
export GOCACHE="$W/go-cache" GOPATH="$W/go" GOTMPDIR="$TMPDIR" GOTELEMETRY=off GOTOOLCHAIN=local
export XDG_STATE_HOME="$W/state" XDG_DATA_HOME="$W/data" HISTFILE=/dev/null
export KDIR="$HOME/datasets/kernels/arm_virt"

mode=${1:-all}
case "$mode" in all|native) ;; *) echo 'usage: commands.sh [all|native]' >&2; exit 2;; esac
scripts="$BASE/out"
sha256sum -c "$scripts/sample.sha256"
# A fresh directory protects the signed-off run, including the original boot.json.
export OUT
OUT=$(mktemp -d "$scripts/replay-XXXXXXXX")
echo "Replay directory: $OUT"
no_vm() {
  if pgrep -a qemu-system | grep -F "$BASE/"; then
    echo 'A VM using this run directory still exists.' >&2
    return 1
  fi
}
no_vm
mkdir -- "$W"  # refuse to touch an existing workspace
cleanup() {
  set +e
  if no_vm; then
    rm -rf -- "$W"
  else
    echo "VM still active. Preserved $W for investigation." >&2
    return 1
  fi
  (pgrep -a qemu-system || true) | cut -d' ' -f1,2 > "$OUT/qemu.after.txt"
  sha256sum -c "$scripts/sample.sha256" > "$OUT/sha256.check"
}
trap cleanup EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_RUNTIME_DIR"
(pgrep -a qemu-system || true) | cut -d' ' -f1,2 > "$OUT/qemu.before.txt"
# The original inspection used cat emu_boot_probe.py and unzip -l sample.fw.
unzip -l sample.fw > "$OUT/outer-list.txt"
bash "$scripts/layout.sh"
bash "$scripts/info.sh"
run_vm() {
  local runner=$1 folder=$2
  no_vm
  mkdir -p "$folder"
  OUT="$folder" "$PY" "$scripts/$runner" > "$folder/vm.log" 2>&1
}
pack() {
  local packer=$1 folder=$2
  mkdir -p "$folder"
  OUT="$scripts" "$PY" "$scripts/$packer" > "$folder/pack.log" 2>&1
}
if [[ $mode == all ]]; then
  (cd "$W/pkg" && binwalk F9_sw_D19.bin) > "$OUT/binwalk.log" 2>&1
  # probe.sh runs the supplied script from ~/IotAgentQemu and records its real exit code.
  no_vm
  date -Is > "$OUT/boot.started"
  bash "$scripts/probe.sh" || echo 'Inspect boot.log'
  date -Is > "$OUT/boot.finished"
  no_vm
  bash "$scripts/capture.sh"
  no_vm
  bash "$scripts/vendor.sh"
  no_vm
  bash "$scripts/vendor.sh" arm926 arm926
  pack pack-original.py "$OUT/original-cpio"
  run_vm vm.py "$OUT/original-cpio" || echo 'Expected failure of original CPIO on armmp, see console.log'
fi
pack pack.py "$OUT"
run_vm vm.py "$OUT"
if [[ $mode == all ]]; then
  pack pack-diag.py "$OUT/diag"
  run_vm vm-diag.py "$OUT/diag"
  for scenario in fb fb-root; do
    no_vm
    mkdir -p "$OUT/$scenario"
    dt=framebuffer.py
    if [[ $scenario == fb-root ]]; then dt=framebuffer-root.py; fi
    "$PY" "$scripts/$dt" > "$OUT/$scenario/dtb.log" 2>&1
    run_vm vm-fb.py "$OUT/$scenario"
  done
  no_vm
  mkdir -p "$OUT/observed"
  date -Is > "$OUT/observed/started"
  (cd "$HOME/IotAgentQemu" && "$PY" "$scripts/observe.py") > "$OUT/observed/boot.log" 2>&1
  date -Is > "$OUT/observed/finished"
fi
no_vm
sha256sum -c "$scripts/sample.sha256"
