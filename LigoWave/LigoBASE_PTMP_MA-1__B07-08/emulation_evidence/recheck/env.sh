export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
LAB="$HOME/lab_runs/B07-08"
cd "$LAB" || exit 1
W="$LAB/_work/recheck"
S="$LAB/out/recheck"
P="${B07_RESULTS:-$LAB/out}"
O="$P/recheck"
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" HISTFILE=/dev/null
PY="$HOME/.conda/envs/iotverify/bin/python"
R="$W/extracted/1411711966/rootfs"
export GOCACHE="$W/cache/go-build" GOTMPDIR="$TMPDIR" GOPATH="$W/gopath" GOENV=off GOTOOLCHAIN=local
K="$HOME/datasets/kernels/arm_virt"
isolate_lab() {
  bwrap --ro-bind / / --dev /dev --proc /proc --bind "$W" "$W" --bind "$O" "$O" --bind "$P/boot.json" "$P/boot.json" --die-with-parent "$@"
}
