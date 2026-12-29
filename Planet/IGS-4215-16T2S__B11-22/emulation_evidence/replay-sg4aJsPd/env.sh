export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B11-22" || exit 1
umask 077
export BASE="$PWD" W="$PWD/_work" O="$PWD/out" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$W/tmp" TEMP="$W/tmp" TMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" PYTHONNOUSERSITE=1
export LC_ALL=C
export GOCACHE="$W/cache/go" GOPATH="$W/gopath" GOMODCACHE="$W/gopath/pkg/mod" GOTOOLCHAIN=local GOMAXPROCS=4
export XDG_STATE_HOME="$W/state" PYTHONPYCACHEPREFIX="$W/cache/python" XDG_RUNTIME_DIR="$W/tmp" PYTHONUTF8=1
export IOT_QEMU_MIPSEB="$O/probe-qemu.sh"
