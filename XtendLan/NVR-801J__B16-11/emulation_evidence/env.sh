set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-11"
export B="$PWD" O="$PWD/out" W="$PWD/_work" PY="$HOME/.conda/envs/iotverify/bin/python"
if [[ ${B16_REPLAY:-} =~ ^replay\.[[:alnum:]]+$ ]]; then export O="$B/out/$B16_REPLAY"; fi
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" PYTHONDONTWRITEBYTECODE=1 GOCACHE="$W/cache/go" GOTMPDIR="$W/tmp" GOTELEMETRY=off
export XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" XDG_STATE_HOME="$W/state" XDG_RUNTIME_DIR="$W/runtime"
ulimit -c 0
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_RUNTIME_DIR" "$W/unpack" "$O"
