#!/usr/bin/env bash
# Tsinghua only. From another host:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-18/out/commands.sh'
# Full replay writes to a fresh out/replay-... directory. No resident VM.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B14-18
export BASE="$PWD" W="$PWD/_work" S="$PWD/out"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" GOCACHE="$W/cache/go"
export XDG_CONFIG_HOME="$W/config" GOPATH="$W/gopath" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
mode=${1:---full}
case "$mode" in
  --full|--baseline) ;;
  --help) echo 'commands.sh [--full|--baseline]  # --baseline runs only the helper and the Malta baseline'; exit 0 ;;
  *) echo "Unknown argument $mode" >&2; exit 2 ;;
esac
sha256sum -c "$S/sample.sha256"
export O="$S/replay-$(date +%Y%m%dT%H%M%S)-$$"
mkdir "$O"
# Refuse to reuse or clean a pre-existing work tree.
mkdir "$W"
cleanup() {
  status=$?
  trap - EXIT
  cd "$BASE"
  (pgrep -a qemu-system || true) | cut -d' ' -f1-2 >"$O/qemu.after"
  sha256sum -c "$S/sample.sha256" >"$O/post.sha256.log" || status=1
  if [[ "$W" == "$BASE/_work" && -d "$W" && ! -L "$W" ]]; then rm -rf -- "$W"; fi
  echo "Results: $O"
  exit "$status"
}
trap cleanup EXIT
mkdir "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$GOPATH"
(pgrep -a qemu-system || true) | cut -d' ' -f1-2 >"$O/qemu.before"
bash "$S/extract.sh"
bash "$S/inputs.sh"
# Original run used O=$BASE/out. On replay, change only the output directory.
export XDG_CONFIG_HOME="$W/config" GOPATH="$W/gopath" GOTMPDIR="$TMPDIR" GOTELEMETRY=off
mkdir -p "$XDG_CONFIG_HOME" "$GOPATH"
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B14-18/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
printf '%s\n' "$rc" > "$O/boot.exit"
cd "$BASE"
# The tool exits before --json on NoWebDaemon. Preserve its verbatim JSON stdout.
if [[ ! -s "$O/boot.json" ]] && python -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
fi
if [[ "$mode" == --full ]]; then
  LOAD_MODE=elf python "$S/vendor.py"
  LOAD_MODE=loader python "$S/vendor.py"
fi
cp "$S/guest-init.sh" "$O/guest-init.sh"
bash "$S/pack.sh"
CHECK_ASSETS=no python "$S/boot-malta.py"
if [[ "$mode" == --full ]]; then
  bash "$S/board.sh"
  bash "$S/check.sh"
fi
python "$S/verify.py" | tee "$O/verification.txt"

