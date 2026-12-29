#!/usr/bin/env bash
# Run in ~/lab_runs/B04-20 after the recorded final VM has exited.
set -euo pipefail
source out/qt242/env.sh
E=out/qt242
grep -q '^exit 0 ' "$E/final/state.txt"
bash "$E/report.sh" final
python "$E/index.py"
python "$E/check.py" > "$E/checks.txt"
for f in netstat.txt interfaces.txt host-ss.txt guestnet.txt console.log probes.txt home.txt packets.txt run.json checks.txt runs.tsv; do
    cp -p "$E/$f" "out/$f"
done
cp -p "$E/final/emac.pcap" out/http.pcap
cp -p "$E/final/board.log" out/board.log
cp -p "$E/final/trace.log" out/qemu-trace.log
cp -p "$E/final/state.txt" out/qemu-state.txt
cat out/checks.txt
