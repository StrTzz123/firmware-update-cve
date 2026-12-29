#!/usr/bin/env bash
set -eu
cd "$O"
cp verified/{console.log,observe.log,host-ss.txt,netstat.txt,interfaces.txt,processes.txt} .
cp verified/web/probes.txt probes.txt
python - <<'PY'
import json,re,pathlib
p=pathlib.Path('verified')
ports=list(map(int,(p/'ports.txt').read_text().split()))
obs=(p/'observe.log').read_text(errors='replace')
summary={'machine':'QEMU virt (aarch64, TCG)','kernel':(p/'console.log').read_text(errors='replace').splitlines()[1],
'firmware':'TEW-929DRU 1.0.0.15','firmware_init':'/init','observed_procd_init_complete':'procd: - init complete -' in obs,
'port_forwards_during_run':{f'127.0.0.1:{v}':f'192.168.10.1:{k}' for v,k in zip(ports,[80,443])},
'probes':{},'qemu_timeline':(p/'timeline.txt').read_text().splitlines()}
for run in ['web','repeat']:
  summary['probes'][run]=(p/run/'summary.txt').read_text().splitlines()
pathlib.Path('result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
PY
