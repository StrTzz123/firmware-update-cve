#!/usr/bin/env bash
# From the client run
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-11/out/commands.sh'
# Reproduce the valid boot attempts on the remote host. Results in out/replay.XXXXXXXX.
# Each run.log records the full command including the ephemeral loopback port.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-11"
B="$PWD"
test "$B" = "$HOME/lab_runs/B16-11"
test ! -L out
sha256sum -c out/checksums.before
if ! mkdir "$B/_work"; then echo 'Existing _work, stopping to protect current run.' >&2; exit 1; fi
R=$(mktemp -d "$B/out/replay.XXXXXXXX")
export B16_REPLAY="${R##*/}"
trap 'bash "$B/out/cleanup.sh"' EXIT
cp "$B"/out/*.{sh,py} "$R/"
. "$B/out/env.sh"
[ "$O" = "$R" ]
echo "Replay in $O"
sed -n '1,125p' emu_boot_probe.py
bash "$O/prepare.sh"        # 7z x twice, binwalk, strip uImage headers, CramFS, tar, file/readelf
bash "$O/probe.sh"          # cd ~/IotAgentQemu, emu_boot_probe.py --rootfs "$W/rootfs" --probe 'GET /' --json "$O/boot.json"
cat "$O/boot.log"
bash "$O/kernel.sh"         # inspect the firmware zImage and local ARM virt kernel
# All calls below are synchronous. mkinitrd.py builds one newc image per boot.
# runvm.py launches qemu-system-arm, records serial, checks ss, calls curl for GET /, stops and waits.
for mode in vendor initial virt detail app; do
  bash "$O/one.sh" "$mode"
done
# EXIT trap checks pgrep, hashes the inputs and removes _work/.
