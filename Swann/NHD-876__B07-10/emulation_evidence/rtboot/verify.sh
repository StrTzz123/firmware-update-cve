#!/usr/bin/env bash
set -eu
cd "$HOME/lab_runs/B07-10"
{
  date -u
  echo '0e27dd35860dad7ec9c029a025d47d3e17f26ffb646c506de07e4a8a33f679a9  sample.fw' | sha256sum -c -
  sha256sum sample.fw
  echo 'pgrep -a qemu-system | filter B07-10 VM names / paths (unrelated jobs omitted)'
  (pgrep -a qemu-system || :) | awk '/B07-10[-\/]/ {print; matches++} END {print "Matching VMs: " matches+0; if(matches) exit 1}'
  if [ -d _work ]; then echo '_work still exists'; else echo '_work removed'; fi
  python - <<'PY'
import json,subprocess
from pathlib import Path
for name,d in json.loads(Path("out/manual.json").read_text()).items():
    p=d["forward"].split(' ')[0].split(':')[-1]
    ss=subprocess.check_output(['ss','-H','-ltn','sport = :'+p],text=True)
    print(name,'PID',d['pid'],'QEMU exit',d['qemu_exit'],'port',p,'listening after run:',bool(ss.strip()))
    for row in d['probes']:
        print(row)
PY
} > out/cleanup.txt 2>&1
cat out/cleanup.txt

