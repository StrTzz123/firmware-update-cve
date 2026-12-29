#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-06/out/commands.sh'
# 默认重放所有步骤。加 --web 可仅重放解包、指定工具和最后一次 Malta 试验。
set -Eeuo pipefail
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B15-06"
export BASE="$PWD" W="$PWD/_work" SCRIPTS="$PWD/out/scripts" PY="$HOME/.conda/envs/iotverify/bin/python"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config"
export GOPATH="$W/go" GOCACHE="$W/cache/go" GOTELEMETRY=off
case "${1:---all}" in --all|--web) ;; *) echo 'Usage: commands.sh [--all|--web]' >&2; exit 2;; esac
# 限于本次已确认的样本。每次重放使用独立目录，保留原始记录。
sha256sum -c out/sample.sha256
export OUT="$BASE/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$OUT"
echo "Output: $OUT"
mkdir "$W" || { echo '已有 _work，拒绝覆盖。' >&2; exit 1; }
task_processes() {
  { pgrep -a qemu-system || true; } | awk -v me="$W/" 'index($0,me)'
}
cleanup() {
  local rc=$?
  trap - EXIT
  if test -n "$(task_processes)"; then
    task_processes > "$OUT/processes-left.txt"
    echo '任务进程未退出，保留现场，请查 processes-left.txt。' >&2
    exit 1
  fi
  rm -rf -- "$W"
  {
    date -Is
    sha256sum -c "$OUT/sample.sha256"
    echo '_work removed'
    echo 'pgrep -a qemu-system (other jobs: PID and executable only)'
    { pgrep -a qemu-system || true; } | awk -v me="$W/" 'index($0,me){print;next} {print $1,$2,"(unrelated)"}'
    echo 'Task QEMU count: 0'
  } > "$OUT/cleanup.txt"
  exit "$rc"
}
trap cleanup EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
bash "$SCRIPTS/extract.sh"
bash "$SCRIPTS/layout.sh"
bash "$SCRIPTS/environment.sh"
# 第一台虚拟机由 emu_boot_probe.py 管理。工具非零退出仍保留输出并进行手工启动。
bash "$SCRIPTS/harness.sh" || echo 'Harness error, see boot.log'
test -z "$(task_processes)"
if [[ "${1:---all}" == --all ]]; then
  bash "$SCRIPTS/mkinitrd.sh"
  "$PY" "$SCRIPTS/run-vm.py" malta-01
  bash "$SCRIPTS/mkinitrd2.sh"
  "$PY" "$SCRIPTS/run-vm.py" malta-02
  for n in 03 04; do
    bash "$SCRIPTS/mkinitrd3.sh" "$n"
    "$PY" "$SCRIPTS/run-vm.py" "malta-$n"
  done
  "$PY" "$SCRIPTS/original.py"
  "$PY" "$SCRIPTS/original.py" --direct
fi
bash "$SCRIPTS/mkinitrd3.sh" 05
"$PY" "$SCRIPTS/run-vm.py" malta-05
"$PY" "$SCRIPTS/collect.py"
