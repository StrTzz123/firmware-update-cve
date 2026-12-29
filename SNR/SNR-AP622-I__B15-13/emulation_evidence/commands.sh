#!/usr/bin/env bash
# On the local client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-13/out/commands.sh'
# Run on Tsinghua. Scripts linked here contain the exact command lines. Original
# helper stdout, JSON and per-attempt launch scripts are preserved under out/.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B15-13"
export TMPDIR="$PWD/_work/tmp" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$PWD/_work/cache" LC_ALL=C
# Keep all future runs separate. Do not take over an existing work directory.
mkdir _work || { echo 'Existing _work directory; refusing to overwrite.' >&2; exit 1; }
run="replay-$(date +%Y%m%d-%H%M%S)-$$"
export RUN_DIR="$PWD/out/$run"
mkdir "$RUN_DIR"
cleanup() {
  cd "$HOME/lab_runs/B15-13"
  pgrep -a qemu-system >"$RUN_DIR/qemu.after.txt" || :
  sha256sum -c out/sample.sha256 >"$RUN_DIR/sample-check.txt"
  rm -rf -- "$PWD/_work"
}
trap cleanup EXIT
trap 'exit 130' HUP INT TERM
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
pgrep -a qemu-system >"$RUN_DIR/qemu.before.txt" || :
cat emu_boot_probe.py >/dev/null
# tar and unsquashfs, ELF headers, then the supplied probe in ~/IotAgentQemu.
bash out/prepare.sh
cat "$RUN_DIR/boot.log"
unsquashfs -lln _work/sysupgrade-snr-ap622-i/root >_work/sq.lst 2>"$RUN_DIR/list.stderr"
python out/check-layout.py | tee "$RUN_DIR/layout-check.txt"
# The original attempt returned UnsupportedArch. The helper never launched a VM.
# Optional local reuse of the two Debian installer files, validated against
# Debian's published checksums by get-kernel.sh before use.
if [[ -f out/netboot-cache/linux && -f out/netboot-cache/initrd.gz ]]; then
  mkdir -p _work/debian
  cp out/netboot-cache/{linux,initrd.gz} _work/debian/
fi
bash out/get-kernel.sh >"$RUN_DIR/get-kernel.log" 2>&1
bash out/modules.sh >"$RUN_DIR/modules.log" 2>&1
bash out/root-archive.sh >"$RUN_DIR/board.log" 2>&1
cp out/{init.sh,observe.sh,launch.sh,pack.py} "$RUN_DIR/"
# The launcher waits for its own single child and cleans it up before returning.
bash out/launch.sh "$run"
python out/serial-sections.py "$RUN_DIR"
python out/verify.py "$RUN_DIR"
echo "Results in $RUN_DIR"
python - "$RUN_DIR/result.json" <<'VERIFY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r['init_complete'], 'No procd completion marker'
for name in ['probes-tls.txt','probes-final-tls.txt']:
    resp=r['responses'][name]
    assert resp['status']=='HTTP/1.1 200 OK' and resp['matches_index'], name
VERIFY
