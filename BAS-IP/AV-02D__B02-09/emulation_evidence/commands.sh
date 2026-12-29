#!/usr/bin/env bash
# Run from the workstation: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-09/out/commands.sh'
# Reproduce the automatic probe and the successful system emulation. Keep existing evidence.
set -Eeuo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B02-09"
B="$PWD"
[[ "$(pwd -P)" == "$HOME/lab_runs/B02-09" && -d out && ! -L out ]]
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.conda/envs/iotverify/bin/python"
sha256sum -c out/inputs.sha256
run="replay-$(date +%Y%m%dT%H%M%S)-$$"
export EVIDENCE="$B/out/$run-input"
mkdir "$B/_work"  # refuse to reuse or remove anyone else's working tree
finish() {
    rc=$?
    trap - EXIT
    set +e
    cd "$B" || exit 1
    all=$(pgrep -a qemu-system)
    ps_rc=$?
    if ((ps_rc > 1)) || grep -Fq "$B/_work/" <<<"$all"; then
        echo 'Cannot confirm VM exit. Work tree retained.' >&2
        exit 1
    fi
    rm -rf -- "$B/_work" || exit 1
    echo "pgrep -a qemu-system: no B02-09 VM. Removed _work."
    sha256sum -c out/inputs.sha256 || exit 1
    exit "$rc"
}
trap finish EXIT
mkdir "$EVIDENCE" _work/tmp
export TMPDIR="$B/_work/tmp" XDG_CACHE_HOME="$B/_work/tmp/cache"
date -Is >"$EVIDENCE/start.txt"
cat emu_boot_probe.py >/dev/null
7z l sample.fw >"$EVIDENCE/archive-list.txt" 2>&1
7z x -o_work/rootfs -y sample.fw >"$EVIDENCE/unpack.log" 2>&1
"$PY" out/metadata.py >"$EVIDENCE/metadata.log" 2>&1
bash out/layout.sh >"$EVIDENCE/layout.txt" 2>&1
rc=0
(
    cd "$HOME/IotAgentQemu" &&
    "$PY" "$B/emu_boot_probe.py" --rootfs "$B/_work/rootfs" --probe "GET /" \
        --json "$EVIDENCE/boot.json" >"$EVIDENCE/boot.log" 2>&1
) || rc=$?
echo "$rc" >"$EVIDENCE/boot.rc"
if [[ ! -s "$EVIDENCE/boot.json" ]] && "$PY" -m json.tool "$EVIDENCE/boot.log" >/dev/null; then
    cp "$EVIDENCE/boot.log" "$EVIDENCE/boot.json"
fi
cat "$EVIDENCE/boot.log"
# Build a temporary Android ARM userspace with the kernel in ~/datasets.
bash out/runtime.sh >"$EVIDENCE/runtime.log" 2>&1
bash out/ext4.sh >"$EVIDENCE/ext4.log" 2>&1
"$PY" out/android.py >"$EVIDENCE/android.log" 2>&1
bash out/zone.sh >"$EVIDENCE/zone.log" 2>&1
bash out/trace-tools.sh >"$EVIDENCE/trace-tools.log" 2>&1
bash out/net-libs.sh >"$EVIDENCE/net-libs.log" 2>&1
sha256sum -c out/dependencies.sha256 >"$EVIDENCE/dependencies.log"
bash out/build.sh >"$EVIDENCE/build.log" 2>&1
"$PY" -u out/vm.py "$run" >"out/$run.log" 2>&1
"$PY" out/verify.py "out/$run" >"out/$run/verification.json"
printf 'VM results in %s/out/%s\n' "$B" "$run"
grep -E 'curl rc=|QEMU exited|task matches=' "out/$run.log"
"$PY" - "out/$run/verification.json" <<'PY'
import json,sys
records=json.load(open(sys.argv[1]))
assert any(r['file'].endswith('-root.http') and r['identical'] and ' 200 ' in r['status'] for r in records), 'No matching HTTP 200 homepage. Inspect UART and probes.'
PY
