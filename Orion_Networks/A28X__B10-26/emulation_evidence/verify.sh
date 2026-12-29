#!/usr/bin/env bash
# Run after the non-persistent guests have stopped.
set -eu
cd "$B"
sha256sum -c "$O/sample.sha256"
cmp "$O/boot.json" "$O/boot.log"
"$PY" - <<'PY'
import json,os
from pathlib import Path
o=Path(os.environ['O'])
assert json.loads((o/'boot.json').read_bytes())['outcome']=='NoWebDaemon'
runs=json.loads((o/'runs.json').read_bytes())
for tag,v in sorted(runs.items(), key=lambda r:r[1]['started']):
    d=o/tag
    assert 'QEMU returncode' in (d/'vm.log').read_text()
    for f in ['console.log','netstat.txt','ss-host.txt','probes.txt','observe.log']:
        assert (d/f).stat().st_size>0,(d,f)
    assert v['guest_snapshot_uptime_s']
    assert 'Linux version 4.19' in (d/'console.log').read_text(errors='replace')
    assert len(v['forward_host_to_guest'])==2
    assert v['curl_exit_codes']
    print(tag,'pid',v['qemu_pid'],'snapshots',len(v['guest_snapshot_uptime_s']),'curl',v['curl_exit_codes'],'HTTP',v['http_status_lines'])
    if Path('/proc',str(v['qemu_pid']),'cmdline').exists():
        cmd=Path('/proc',str(v['qemu_pid']),'cmdline').read_bytes()
        assert b'B10-26-' not in cmd
print('QEMU run records verified:',len(runs))
PY
