#!/bin/bash
# Remote Linux only. From the client:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-21/out/commands.sh'
# Options web and systemd replay individual compatibility passes.
# Historical invocation in out/probe-original.sh, plus each run.log for actual
# qemu, ss, curl arguments and ephemeral ports. Replay keeps these files intact.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B05-21
ORIG=$PWD
mode=${1:-all}
[[ $mode == all || $mode == web || $mode == systemd ]] || { echo 'Usage: bash out/commands.sh [all|web|systemd]'; exit 2; }
sha256sum -c out/sample.sha256
test -f emu_boot_probe.py
# The initial run inspected cat emu_boot_probe.py, then bash out/unpack.sh,
# bash out/probe-original.sh and bash out/pack.sh from the task directory.
# Its harness sample was captured during boot with:
# pgrep -a qemu-system | grep -F "$PWD/" >out/harness-process.txt
# ss -lntp 'sport = :33145 or sport = :50225 or sport = :35507' >out/harness-host-ss.txt
# curl -q -siS --noproxy '*' -H 'Host: 192.168.0.1' -H 'Connection: close' -m 5 \
#   http://127.0.0.1:33145/ >out/harness-curl.txt 2>&1
# Replay uses a short staging path for the harness's Unix sockets.
no_vm() {
  local all
  all=$(pgrep -a qemu-system || :)
  if grep -F "$ORIG/" <<<"$all"; then echo 'B05-21 VM still present'; return 1; fi
  echo 'No B05-21 QEMU process'
}
no_vm
mkdir _work
export LAB=$ORIG/_work
cleanup() {
  cd "$ORIG"
  if no_vm; then rm -rf -- "$ORIG/_work"; fi
  sha256sum -c out/sample.sha256
}
trap cleanup EXIT
export TMPDIR=$LAB/_work/tmp XDG_CACHE_HOME=$LAB/_work/cache PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
dest=$(mktemp -d "$ORIG/out/replay-XXXXXXXX")
echo "Output location $dest"
ln -s "$dest" "$LAB/out"
cp --reflink=auto sample.fw "$LAB/sample.fw"
cp out/{fit.py,unpack.sh,metadata.sh,probe.sh,pack.sh,lab-init,observe,launch.py,diagnose,check-init.sh,control.sh,web-mode.sh,systemd-mode.sh,systemd-wait.sh,systemd-once.sh,systemd-compat.sh,verify.py} "$dest/"
cd "$LAB"
sha256sum sample.fw >out/sample.sha256
bash out/unpack.sh
bash out/metadata.sh
if [[ $mode == all ]]; then
  bash out/probe.sh
  no_vm
  cp "$ORIG/out/with-perleinit/observe" out/observe
fi
bash out/pack.sh >out/pack.log 2>&1
if [[ $mode == all ]]; then
  # The initial packaging mistake is retained in out/attempt1 and not repeated.
  # Its first QEMU was stopped with kill -TERM 735745 after checking the pidfile
  # and its full B05-21 initrd path. All later calls use launch.py's child handle.
  python out/launch.py with-perleinit
  cp out/{inittab.diff,lab-init,observe,pack.sh} out/with-perleinit/
  cp "$ORIG/out/observe" out/observe
  bash out/check-init.sh
  bash out/control.sh
fi
if [[ $mode != systemd ]]; then bash out/web-mode.sh; fi
if [[ $mode == all ]]; then
  bash out/systemd-mode.sh
  bash out/systemd-wait.sh
  bash out/systemd-once.sh
fi
if [[ $mode != web ]]; then bash out/systemd-compat.sh; fi
python out/verify.py >out/verification.txt
cat out/verification.txt
no_vm
