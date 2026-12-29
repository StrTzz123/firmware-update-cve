#!/bin/bash
# On the server: bash ~/lab_runs/B16-22/out/commands.sh
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-22/out/commands.sh'
# Use the original firmware only. Replay outputs have their own subdirectory.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B16-22
. out/env.sh
S=$B/out
sha256sum -c "$S/sample.sha256"
if pgrep -a qemu-system | grep -F "$B/"; then exit 1; fi
mkdir "$W"
export O="$S/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$O"
cp "$S/sample.sha256" "$O/"
trap 'bash "$S/cleanup.sh"' EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
# The saved helpers are the scripts used for each stage.
exec > >(tee "$O/replay.log") 2>&1
echo "Output in $O"
(cd ~/IotAgentQemu && "$PY" "$B/emu_boot_probe.py" --help) >"$O/tool_help.txt"
binwalk sample.fw >"$O/binwalk.txt" 2>&1
"$PY" "$S/unpack.py" >"$O/tlv.txt"
tar -tvf "$W/payload-1000" >"$O/archive.list"
mkdir "$W/rootfs"
(umask 022; tar --no-same-owner --no-same-permissions -xf "$W/payload-1000" -C "$W/rootfs")
bash "$S/layout.sh"
bash "$S/tools.sh"
(qemu-system-arm -machine help; qemu-system-arm --version) >"$O/qemu-machines.txt"
# The tool auto-closes its single QEMU. Keep the raw stdout even if it exits early.
bash "$S/probe-first.sh"
"$PY" "$S/first-evidence.py"
# First pass with original kernel, then ARM virt with the original /sbin/init and rcS.
cp "$S/guest-init.sh" "$O/"
cp "$S/observe-short.sh" "$O/observe.sh"
"$PY" "$S/pack.py"
bash "$S/stock.sh"
"$PY" "$S/run.py" native-init 100
cp "$S/observe.sh" "$O/observe.sh"
"$PY" "$S/pack.py"
"$PY" "$S/run.py" extended 320
# Run the original post-mount part of /etc/preinit to expand the factory config.
cp "$S/guest-preinit.sh" "$O/"
"$PY" "$S/pack.py" --preinit
"$PY" "$S/run.py" preinit 320
"$PY" "$S/collect.py"
