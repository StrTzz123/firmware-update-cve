#!/bin/bash
# On Tsinghua: cd ~/lab_runs/B07-08 && bash out/commands.sh [--web-only]
# Each replay gets a fresh output folder. Original measurements stay in out/.
set -euo pipefail
umask 077
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
cd "$HOME/lab_runs/B07-08"
case "$*" in '') mode=all;; --web-only) mode=web;; *) echo "Usage: bash out/commands.sh [--web-only]" >&2; exit 2;; esac
exec 8>out/recheck/replay.lock
flock -n 8
if [[ -e _work || -L _work ]]; then echo "_work already exists. No changes made." >&2; exit 1; fi
export B07_RESULTS
B07_RESULTS=$(mktemp -d "$PWD/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
source "$HOME/lab_runs/B07-08/out/recheck/env.sh"
printf 'Results: %s\n' "$P"
mkdir "$O"
mkdir _work
vm_free() {
  local list
  list=$(pgrep -a qemu-system || :)
  if grep -E 'B07-08-|/lab_runs/B07-08/' <<<"$list"; then return 1; fi
  return 0
}
finish() {
  local rc=$?
  trap - EXIT
  {
    date -Is
    if vm_free; then
      echo 'pgrep -a qemu-system: no B07-08 instance'
      rm -rf -- "$LAB/_work/recheck" || rc=1
      rmdir -- "$LAB/_work" || rc=1
    else
      echo 'A B07-08 VM is still present. Retained its work area.'
      rc=1
    fi
    sha256sum -c "$S/before.sha256" || rc=1
    echo "exit=$rc"
  } >"$P/cleanup.txt" 2>&1
  cat "$P/cleanup.txt"
  exit "$rc"
}
trap finish EXIT
vm_free
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
date -Is >"$O/start.txt"
sha256sum -c "$S/before.sha256"
sha256sum sample.fw >"$O/before.sha256"
: >"$P/boot.json"
isolate_lab binwalk sample.fw >"$O/binwalk.txt"
isolate_lab ubireader_display_info -s 64 -p 131072 sample.fw >"$O/ubi-info.txt"
bash "$S/layout.sh"
cp "$O/layout.txt" "$P/"
bash "$S/inspect.sh"
if [[ "$mode" = all ]]; then
  vm_free
  date -Is >"$O/probe-start.txt"
  # probe.sh enters ~/IotAgentQemu, uses iotverify Python, --rootfs "$R"
  # --probe "GET /" --json "$P/boot.json" >"$P/boot.log" 2>&1.
  (exec 9>"$S/vm.lock"; flock -n 9; bash "$S/probe.sh")
  date -Is >"$O/probe-end.txt"
  cp "$P"/boot.{json,log,exit} "$O/"
  vm_free
  bash "$S/runvm.sh" baseline
  vm_free
  bash "$S/runvm.sh" native
else
  echo "Automatic probe and kernel comparisons skipped by --web-only." >"$P/mode.txt"
fi
vm_free
bash "$S/runvm.sh" web
cp "$O/web"/{console.log,netstat.txt,probes.txt,host-ss.txt,run.json,curl-*.raw} "$P/"
if [[ "$mode" = all ]]; then
  vm_free
  bash "$S/runvm.sh" zimage
else
  rm -f -- "$P/boot.json"
fi
"$PY" "$S/verify.py" "$R" "$O/web" >"$O/web/asset-check.tsv"
cp "$O/web/asset-check.tsv" "$P/"
cat "$P/asset-check.tsv"
