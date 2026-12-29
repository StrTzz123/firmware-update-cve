#!/bin/bash
set -euo pipefail
umask 077
cd "$HOME/lab_runs/B04-25"
exec 9<"$PWD"
flock -n 9 || { echo 'Another B04-25 replay in progress'; exit 1; }
[[ ! -e _work && ! -L _work ]] || { echo 'Existing _work kept, no replay started'; exit 1; }
export B04_OUTPUT
B04_OUTPUT=$(mktemp -d "$PWD/out/replay-XXXXXXXX")
source out/scripts/env.sh
echo "Replay results: $O"
guard_vm
mkdir "$B/_work"
trap 'bash "$S/cleanup.sh"' EXIT
# ZIP -> MRFS -> FIT -> XZ/newc. Keep all three listings and ELF headers.
bash "$S/extract.sh"
# First use emu_boot_probe.py from ~/IotAgentQemu with GET /.
bash "$S/probe.sh"
# Original kernel and compressed initramfs, no network, bounded to 20 seconds.
bash "$S/vendor.sh"
# Original full init with Linux armmp. Capture early and late listeners.
bash "$S/assemble.sh" early
mkdir "$O/first-virt"
guard_vm
O="$O/first-virt" python -B "$B/out/first-virt/run_vm.py"
guard_vm
# Repeat with the port-80 readiness check and guest socket ownership.
bash "$S/assemble.sh" final
bash "$S/virt.sh"
python -B "$S/verify.py" | tee "$O/checks.txt"
