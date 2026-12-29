#!/bin/bash
# Remote invocation: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-08/out/commands.sh'
# Replay on the same host. Keep the original report and place new logs below out/.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B13-08
umask 077
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
sha256sum -c out/sample.sha256
export REPORT="$PWD/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir "$REPORT"
mkdir _work # use only a fresh directory owned by this replay
export TMPDIR="$PWD/_work" XDG_CACHE_HOME="$PWD/_work/.cache" XDG_CONFIG_HOME="$PWD/_work/.config"
cleanup() {
  if test -e _work/vm.pid || test -e _work/vendor.pid; then
    echo "Before cleanup, check this run's PID file in _work" >&2
    return 1
  fi
  rm -rf -- "$PWD/_work"
  bash out/verify.sh
}
trap cleanup EXIT
ulimit -c 0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-08/emu_boot_probe.py --help) >"$REPORT/help.txt"
{
  date -u; hostname
  file sample.fw
  7z l sample.fw
  7z x -o_work sample.fw
  file _work/*.img
  od -Ax -tx1z -N 160 _work/*.img
  binwalk _work/*.img
  tail -c +65 _work/*.img > _work/root.cramfs
  7z x -o_work/platform _work/root.cramfs
  python out/prepare.py
} >"$REPORT/extraction.log" 2>&1
bash out/layout.sh
bash out/probe.sh
grep -q NoWebDaemon "$REPORT/boot.log" || exit 0
# One guest at a time. No flashing, no host block devices or directory mounts.
bash out/kernel.sh >"$REPORT/kernel.log" 2>&1
bash out/native.sh
python out/pack.py lab/start=out/start.sh lab/observe=out/observe.sh
# The original first attempt was stopped manually after 25.82 s of empty serial.
python out/run.py try1 Octeon68XX 26
python out/run.py try2 MIPS64R2-generic 108
bash out/source.sh >"$REPORT/source.log" 2>&1
bash out/build.sh >"$REPORT/build.log" 2>&1
python out/run.py try3 MIPS64R2-generic 110 --extended
python out/run.py try4 MIPS64R2-generic 20 --extended --trace
tail -110 _work/interrupts.log >"$REPORT/try4/interrupt-tail.log"
bash out/tls-register.sh >"$REPORT/tls-register.log" 2>&1
python out/run.py try5 MIPS64R2-generic 120 --extended
bash out/diagnose.sh
python out/run.py try6 MIPS64R2-generic 105 --extended
bash out/adapt.sh >"$REPORT/adapt.log" 2>&1
python out/run.py try7 MIPS64R2-generic 125 --extended
bash out/no-accelerator.sh
python out/run.py try8 MIPS64R2-generic 130 --extended
bash out/engine.sh
python out/run.py try9 MIPS64R2-generic 125 --extended --more-clients
bash out/engine.sh lab/guest-get=out/guest-get.sh lab/observe=out/observe-final.sh
python out/run.py try10 MIPS64R2-generic 140 --extended --guest-get
python out/decode.py "$REPORT/try10"
bash out/engine.sh lab/guest-get=out/landing.sh lab/observe=out/observe-final.sh
python out/run.py try11 MIPS64R2-generic 140 --extended --guest-get
python out/decode.py "$REPORT/try11"
for name in netstat.txt probes.txt console.log host-ss.txt after-ss.txt run.json guest-https.raw guest-page.raw; do
  if [ -f "$REPORT/try11/$name" ]; then cp "$REPORT/try11/$name" "$REPORT/$name"; fi
done
echo "Replay logs: $REPORT"
