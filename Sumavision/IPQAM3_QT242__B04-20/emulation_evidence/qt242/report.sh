#!/usr/bin/env bash
set -euo pipefail
source out/qt242/env.sh
E=out/qt242
R="$E/$1"
cp "$R/usart0.log" "$E/console.log"
cp "$R/netstat.txt" "$E/host-ss.txt"
cp "$R/guestnet.txt" "$E/guestnet.txt"
cp "$R/probes.txt" "$E/probes.txt"
tcpdump -nn -tttt -r "$R/emac.pcap" > "$E/packets.txt" 2>&1
python - "$E" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
raw=(p/'console.log').read_bytes()
for cmd,fn in [(b'inetstatShow','netstat.txt'),(b'ifShow','interfaces.txt')]:
    start=raw.rfind(cmd+b'\r\n')
    if start<0:raise SystemExit('missing '+repr(cmd))
    stop=raw.find(b'\r\n-> ',start)
    (p/fn).write_bytes(raw[start:stop+2 if stop>=0 else None])
PY
python "$E/summarize.py" "$1"
cp "$R/summary.json" "$E/run.json"
if [[ -f "$R/home.txt" ]]; then cp "$R/home.txt" "$E/home.txt"; fi
