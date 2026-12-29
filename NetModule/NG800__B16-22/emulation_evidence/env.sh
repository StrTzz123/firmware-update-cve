export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-22" || exit 1
export B=$PWD W=$PWD/_work O=$PWD/out PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config PYTHONDONTWRITEBYTECODE=1
export GOCACHE=$W/cache/go-build GOPATH=$W/gopath GOTMPDIR=$W/tmp GOTELEMETRY=off GOTOOLCHAIN=local
export IOT_QEMU_ARM=$O/qemu-arm-log
umask 077
