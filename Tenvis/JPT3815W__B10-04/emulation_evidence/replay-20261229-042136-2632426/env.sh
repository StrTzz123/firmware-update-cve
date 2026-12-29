export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
cd "$HOME/lab_runs/B10-04" || exit 1
LAB="$PWD"
W="$LAB/_work/b4"
O="$LAB/out/replay-20261229-042136-2632426"
PY="$HOME/.conda/envs/iotverify/bin/python"
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" PYTHONDONTWRITEBYTECODE=1
export LC_ALL=C
ROOT="$W/rootfs"
export GOPATH="$W/gopath" GOCACHE="$W/cache/go" GOFLAGS="-p=4 -buildvcs=false" GOMAXPROCS=4
export IOT_QEMU_MIPSEL="$W/qemu-system-mipsel"
