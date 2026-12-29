set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-25"
B=$PWD
S=$B/out/scripts
W=$B/_work/v
O=${B04_OUTPUT:-$B/out}
K=$HOME/datasets/kernels/arm_virt
export W O LC_ALL=C TMPDIR=$W/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config GOCACHE=$W/gocache GOTELEMETRY=off
export GOTMPDIR=$TMPDIR GOMODCACHE=$W/gomodcache GOPROXY=off CCACHE_DISABLE=1 GIT_OPTIONAL_LOCKS=0
[[ "$O" = "$B/out" || "$O" = "$B/out"/replay-* ]]
[[ ! -L "$B/_work" && ! -L "$W" && ! -L "$O" && ! -L "$B/out" ]]
ulimit -c 0
project_vms() { pgrep -a qemu-system | grep -F -- "$B/_work/" || :; }
guard_vm() {
  if [[ -n $(project_vms) ]]; then echo 'A VM already uses the B04-25 workspace'; return 1; fi
  { date -Is; pgrep -a qemu-system | cut -d' ' -f1,2 || echo 'no qemu-system process'; } >> "$O/pgrep.txt"
}
