set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
export GOCACHE="$W/cache/go-build" GOPATH="$W/go" GOTMPDIR="$TMPDIR" GOPROXY=off GOTOOLCHAIN=local GOENV=off
cd "$HOME/IotAgentQemu"
"$PY" "$BASE/emu_boot_probe.py" --help >"$O/probe-help.txt" 2>&1
rc=0
"$PY" "$BASE/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 || rc=$?
echo "$rc" >"$O/boot.rc"
# The helper prints JSON but skips --json on early return. Only copy valid JSON.
if [ ! -s "$O/boot.json" ] && "$PY" -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
  echo 'copied verbatim from stdout on early exit' >"$O/boot.source"
fi
cat "$O/boot.log"
