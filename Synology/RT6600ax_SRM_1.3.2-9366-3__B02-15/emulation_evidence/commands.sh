#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-15/out/commands.sh'
# Run serially under a new output directory. See the adjacent scripts for every guest and host command.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B02-15"
export B="$PWD" W="$PWD/_work" PY="$HOME/.conda/envs/iotverify/bin/python"
src="$B/out"
case "${1:-all}" in
  all) modes=(native extended steady) ;;
  steady) modes=(steady) ;;
  *) echo 'usage: bash out/commands.sh [all|steady]' >&2; exit 2 ;;
esac
sha256sum -c "$src/sample.sha256"
mkdir "$W" # Never overwrite an existing run
export O="$src/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$O"
echo "$O"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache"
mkdir "$W/tmp" "$W/cache"
finish() {
  rc=$?
  trap - EXIT
  set +e
  for f in "$W"/*.pid; do
    [[ -f "$f" ]] || continue
    pid=$(cat "$f")
    [[ "$pid" =~ ^[0-9]+$ ]] || continue
    if [[ "$(readlink "/proc/$pid/exe")" == */qemu-system-aarch64 ]] &&
       grep -zFxq "$f" "/proc/$pid/cmdline"; then
      kill -TERM "$pid"
      sleep 2
    fi
  done
  {
    date -Is
    sha256sum -c "$O/sample.sha256" || rc=1
    echo "pgrep -a qemu-system (filter by this run's _work/ path)"
    if pgrep -a qemu-system | grep -F "$W/"; then
      echo 'VM still present'; rc=1
    else
      echo 'no matching VM'
      rm -rf -- "$W"
      test ! -e "$W" && echo '_work removed' || rc=1
    fi
  } > "$O/cleanup.txt" 2>&1
  cat "$O/cleanup.txt"
  exit "$rc"
}
trap finish EXIT
cp "$src"/*.py "$src"/*.sh "$O/"
bash "$O/unpack.sh"
bash "$O/probe.sh"
cat "$O/boot.log"
bash "$O/kernel.sh" > "$O/kernel.log" 2>&1
if [[ "${1:-all}" == all ]]; then
  bash "$O/raw.sh" > "$O/raw.log" 2>&1
  bash "$O/mkdiag.sh" > "$O/mkdiag.log" 2>&1
  "$PY" -u "$O/run_vm.py" diag 80 > "$O/diag.log" 2>&1
else
  gzip -dc "$W/tools/boot/vmlinuz-6.8.0-31-generic" > "$W/Image"
fi
bash "$O/base-fetch.sh" > "$O/base-fetch.log" 2>&1
bash "$O/prepare-base.sh" > "$O/prepare-base.log" 2>&1
for mode in "${modes[@]}"; do
  case "$mode" in
    native) export BOOT_SECONDS=165 ;;
    extended) export BOOT_SECONDS=390 ;;
    steady) export BOOT_SECONDS=570 ;;
  esac
  bash "$O/mkfull.sh" "$mode" > "$O/mk$mode.log" 2>&1
  "$PY" -u "$O/run_vm.py" "$mode" 80 8000 443 8001 > "$O/$mode.log" 2>&1
done
cp "$O/console.steady.log" "$O/console.log"
cp "$O/netstat.steady.txt" "$O/netstat.txt"
cp "$O/probes.steady.txt" "$O/probes.txt"
cp "$O/host-ss.steady.txt" "$O/host-ss.txt"
cat "$O/steady-asset/asset-check.txt"
