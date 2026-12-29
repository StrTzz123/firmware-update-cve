#!/usr/bin/env python3
"""Summarize recorded runs only. Keep the original UART captures intact."""
import json, re, hashlib, shutil
from pathlib import Path
from datetime import datetime
root = Path(__file__).resolve().parent
result = []
prev = None
for name in ('vendor','compat','pty','pty2','trace'):
    p = root/name
    lines = (p/'events.log').read_text().splitlines()
    start = datetime.fromisoformat(lines[0].split()[0])
    end = datetime.fromisoformat(lines[-1].split()[0])
    assert not prev or prev <= start, 'VM overlap'
    prev = end
    pid = int(lines[0].split('pid=')[1])
    console = (p/'console.log').read_bytes()
    listen = (p/'netstat.txt').read_bytes()
    requests = json.loads((p/'http.json').read_bytes())
    for req in requests:
        assert req['bytes'] == (p/(req['phase']+'.http')).stat().st_size
    assert len(requests)==3
    assert (p/'host-ss.txt').read_text().count('pid=%d,'%pid)==len(requests)
    assert 'QEMU exit=0' in lines[-1] and b'reboot: Power down' in console
    assert not (p/'host-ss-after.txt').read_bytes()
    assert console.count(b'=== SNAPSHOT ')==4
    assert listen.count(b'=== NETSTAT ')==4
    result.append(dict(run=name,pid=pid,started=start.isoformat(),ended=end.isoformat(),
        serial_sha256=hashlib.sha256(console).hexdigest(),qemu_rc=0,
        power_down=True,host_port_released=True,
        netstat_valid=b'invalid option' not in listen,
        guest_socket_samples=sorted({l.decode().rstrip() for l in listen.splitlines() if l.startswith((b'udp ',b'tcp ',b'tcp6 ',b'udp6 '))}),
        ptz_success_lines=console.count(b'workthread: ptz init succeed.'),
        ptz_failure_lines=console.count(b'workthread: ptz init failed!'),
        web_failure_lines=console.count(b'workthread: websvr start failed!'),
        http=requests))
for filename in ['console.log','netstat.txt','probes.txt','host-ss.txt','qemu.cmd']:
    shutil.copyfile(root/'trace'/filename,root/filename)
buf = (root/'console.log').read_bytes()
block = re.search(rb'=== DEV TRACE ===.*?=== END DEV TRACE ===[\r\n]*',buf,re.S)
if block:
    (root/'device-trace.txt').write_bytes(block[0])
(root/'runs.json').write_text(json.dumps(result,indent=2)+'\n')
print('Verified five sequential QEMU sessions, 20 snapshots, 15 curl captures and host port release.')

