export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
export LAB="$HOME/lab_runs/B13-23" PYTHONDONTWRITEBYTECODE=1
export W="$LAB/_work" OUT="$LAB/out" HARNESS="$HOME/IotAgentQemu"
if [[ ${B13_REPLAY:-} =~ ^replay-[0-9]{8}-[0-9]{6}-[0-9]+$ ]]; then export OUT="$LAB/out/$B13_REPLAY"; fi
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" TMP="$W/tmp" TEMP="$W/tmp"
export PY="$HOME/.conda/envs/iotverify/bin/python"
cd "$LAB" || exit 1
umask 077
ulimit -c 0
export ROOT="$W/extracted/1637422566/rootfs" KDIR="$HOME/datasets/kernels/arm_virt"
export GOCACHE="$W/cache/go" GOPATH="$W/go" GOMODCACHE="$W/go/pkg/mod" GOTELEMETRY=off GOENV=off GOMAXPROCS=4
export LC_ALL=C
