export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
LAB="$HOME/lab_runs/B07-08"
cd "$LAB"
W="$LAB/_work"
O="$LAB/out"
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" HISTFILE=/dev/null
PY="$HOME/.conda/envs/iotverify/bin/python"
H="$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness"
R="$W/extracted/1411711966/rootfs"
export GOCACHE="$W/cache/go-build" GOTMPDIR="$TMPDIR" GOPATH="$W/gopath" GOENV=off GOTOOLCHAIN=local
K="$HOME/datasets/kernels/arm_virt"
isolate_lab() {
  bwrap --ro-bind / / --dev /dev --proc /proc --bind "$LAB" "$LAB" --ro-bind "$LAB/sample.fw" "$LAB/sample.fw" --die-with-parent "$@"
}
