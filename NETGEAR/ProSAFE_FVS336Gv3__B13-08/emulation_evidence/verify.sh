#!/bin/bash
set -eu
cd "$HOME/lab_runs/B13-08"
r=${REPORT:-$PWD/out}
{
  echo "UTC $(date -u +%FT%TZ)"
  sha256sum -c out/sample.sha256
  if test ! -d _work; then echo '_work absent'; else echo '_work remains'; exit 1; fi
  echo 'pgrep -a qemu-system (only task matches shown)'
  pgrep -a qemu-system | grep -F "$PWD/_work/" || echo '(no match)'
  echo 'pgrep -af anchored QEMU binary, filtered to this directory'
  if pgrep -af '^([^ ]*/)?qemu-system-' | grep -F "$PWD/_work/"; then exit 1; else echo '(no match)'; fi
  echo 'Recorded VM PIDs, checking for live qemu-system'
  python - "$r" <<'PY'
import json,sys,pathlib
for p in sorted(pathlib.Path(sys.argv[1]).glob("try*/run.json")):
    pid=json.loads(p.read_text())['pid']
    proc=pathlib.Path('/proc')/str(pid)/'comm'
    status=proc.read_text().strip() if proc.exists() else "gone"
    print(p.parent.name, pid, status)
    assert not status.startswith("qemu-system")
PY
} >"$r/cleanup.txt" 2>&1
cat "$r/cleanup.txt"
