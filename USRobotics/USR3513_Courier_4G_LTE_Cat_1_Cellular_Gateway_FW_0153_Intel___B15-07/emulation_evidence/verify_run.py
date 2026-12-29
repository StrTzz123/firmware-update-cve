#!/usr/bin/env python3
"""Summarize the captured guest and loopback evidence without modifying it."""
from pathlib import Path
import sys, json, hashlib, re
top = Path(sys.argv[1])
def capture(base):
    def read(name):
        return (base/name).read_text(errors='replace').strip()
    console=read("console.log")
    status={}
    for part in read("state.txt").split('\n\n'):
        entry=dict(s.split('=',1) for s in part.splitlines() if '=' in s)
        status[entry.pop('Id')]=entry
    data=(base/'probes.txt').read_bytes()
    head,sep,body=data.partition(b'\r\n\r\n')
    assert sep
    lines=head.decode('latin1').split('\r\n')
    headers=dict((k.lower(),v.strip()) for k,v in (s.split(':',1) for s in lines[1:]))
    assert len(body)==int(headers.get('content-length',len(body)))
    assert read('curl.exit')=='0' and read('qemu.exit')=='0'
    assert 'Reached target Multi-User System.' in console
    assert status['multi-user.target']['ActiveState']=='active'
    assert status['lighttpd.service']['SubState']=='running'
    assert '127.0.0.1:18057' in read('host-ss.txt') and '18057' not in read('host-ss-after.txt')
    assert '192.168.10.250:80 ' in read('netstat-p.txt')
    assert read('pid1.txt')=='systemd'
    return dict(start_utc=read('start.utc'),end_utc=read('end.utc'),uname=read('uname.txt'),
        multi_user=True,boot_s=float(re.search(r'Startup finished in .* = ([.0-9]+)s',console).group(1)),
        probe_utc=read('probe.utc'),host_port=18057,guest='192.168.10.250:80',
        request='GET /',status=lines[0],server=headers.get('server'),
        challenge=headers.get('www-authenticate'),bytes=len(data),body_bytes=len(body),
        body_sha256=hashlib.sha256(body).hexdigest(),services=status,
        failed_units=re.findall(r'^\* (\S+\.service)\s+loaded failed',read('failed.txt'),re.M),
        monitor_parse_errors=read('units.log').count('integer expression expected'),
        qemu_exit=int(read('qemu.exit')),power_down='reboot: Power down' in console)
summary={'probe_tool':json.loads((top/'boot.json').read_text())}
if (top/'probes.txt').exists():
    summary['ext3_512MiB']=capture(top)
summary['fat32_2GiB']=capture(top/'fat32')
print(json.dumps(summary,ensure_ascii=False,indent=2))
