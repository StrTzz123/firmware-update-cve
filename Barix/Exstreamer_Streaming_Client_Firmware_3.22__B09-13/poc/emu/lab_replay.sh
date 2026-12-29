#!/usr/bin/env bash
# Re-run the Codex full-system emulation (stream-chain + rupdate-pic) inside report_dir/_work/lab.
# The Codex scripts are copied unmodified except for (1) the hard-coded lab path and (2) the GDB
# stub socket path, which is made relative because the report_dir path exceeds the 108-byte AF_UNIX limit.
set -euo pipefail
RD=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Barix/Exstreamer_Streaming_Client_Firmware_3.22__B09-13
LAB=$RD/_work/lab
rm -rf "$LAB"
mkdir -p "$LAB/out"
cp -a "$RD"/emulation_evidence/*.py "$RD"/emulation_evidence/*.sh "$RD"/emulation_evidence/sample.sha256 "$LAB/out/"
cp -a "$RD"/emulation_evidence/README_run.md "$LAB/out/README_run.codex.md"
cp -a /home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_09/barix/streaming_client_kit_v322_20220308.zip "$LAB/sample.fw"
cp -a "$HOME/lab_runs/B09-13/emu_boot_probe.py" "$LAB/"
sed -i "s#^cd \"\$HOME/lab_runs/B09-13\"#cd \"$LAB\"#" "$LAB/out/commands.sh"
sed -i "s#sockpath=w/'board.sock'#sockpath=Path('_work/board.sock')#" "$LAB/out/qemu_run.py"
grep -n "^cd \|sockpath=" "$LAB/out/commands.sh" "$LAB/out/qemu_run.py"
date -u
bash "$LAB/out/commands.sh"
rc=$?
echo "commands.sh exit $rc"
date -u
ls -la "$LAB/out" | tail -30
