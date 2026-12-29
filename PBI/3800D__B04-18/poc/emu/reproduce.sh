#!/usr/bin/env bash
# Re-run both emulation levels of the B04-18 report (PBI 3800D, 38DR003F).
#   usage: reproduce.sh <scratch_dir>          e.g.  poc/emu/reproduce.sh "$PWD/_work"
# Level 1: qemu-system-sh4 full-system guest with the unmodified vendor Apache + upgrade.cgi (poc_web.py is run too).
# Level 2: qemu-sh4 user mode, vendor forceupgrade script with an unsigned crafted update package in a bwrap jail.
# Only <scratch_dir> is written; the firmware file is read-only; one QEMU VM at a time, closed at the end.
set -euo pipefail
S="$(cd "$(dirname "$0")" && pwd)"; RD="$(cd "$S/../.." && pwd)"
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_04/pbi/38DR003F.zip
PY=$HOME/.conda/envs/iotverify/bin/python
export PYTHONDONTWRITEBYTECODE=1
W=$1; mkdir -p "$W"; W="$(cd "$W" && pwd)"
echo "## $(date -u +%FT%TZ) sha256 $(sha256sum "$FW" | cut -d' ' -f1)  $(basename "$FW")"
echo "## Level 1: build guest"
bash "$S/build_guest.sh" "$FW" "$RD/emulation_evidence/runtime" "$W"
echo "## Level 1: boot + probes"
"$PY" "$S/run_vm.py" "$W/emu"
echo "## Level 2: vendor forceupgrade with a crafted unsigned package (qemu-sh4 user mode, bwrap jail)"
bash "$S/l2_unsigned_update.sh" "$RD/emulation_evidence/runtime" "$W/emu/target" "$W" | tee "$W/l2_unsigned_update.log"
echo "## $(date -u +%FT%TZ) done; QEMU processes of this report:"
pgrep -a qemu-system | grep B04-18 || echo "none"
