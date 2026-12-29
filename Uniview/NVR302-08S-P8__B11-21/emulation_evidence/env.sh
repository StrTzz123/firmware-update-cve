export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B11-21" || exit 1
umask 077
export LAB="$PWD" TMPDIR="$PWD/_work/tmp" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$PWD/_work/cache"
export XDG_CONFIG_HOME="$PWD/_work/config" GOCACHE="$PWD/_work/go-cache" GOTMPDIR="$TMPDIR" GOTELEMETRY=off GOMAXPROCS=4
export IOT_QEMU_ARM="$PWD/out/qemu-harness.py"
ulimit -c 0
