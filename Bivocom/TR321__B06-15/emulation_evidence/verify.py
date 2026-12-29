#!/usr/bin/env python3
"""Check recorded data without starting a VM. Run from the run directory."""
from pathlib import Path
import hashlib, json, re, sys
out=Path("out")
def require(condition, msg):
    if not condition:
        raise SystemExit("check failed: "+msg)
for name in ("A","B"):
    d=out/name
    h=json.loads((d/'boot.json').read_text())
    orig=json.loads((d/'initial/boot.json').read_text())
    print(name, 'probe HTTP before/after:',orig['readiness']['http_status'],h['readiness']['http_status'])
    require(h['outcome']=='ReachOK' and h['probes'][0]['resp_head'].startswith('HTTP/1.1 200'),name+' harness GET')
    require(h==json.loads((d/'boot.log').read_text()),'probe stdout JSON')
    for session in (d,d/'recheck'):
        info=json.loads((session/'full.json').read_text())
        case=str(session)+' '
        con=(session/'console.log').read_bytes()
        trace=(session/'observer.log').read_bytes()
        require(b'procd: - init -' in con and b'boot complete !!!' in con and b'Kernel panic' not in con,case+'init')
        require(b'@@DONE' in trace and re.search(rb'(?m)^\s*1\s+.*?/sbin/procd', (session/'ps.txt').read_bytes()),case+'procd PID 1')
        require(info['qemu_exit']==0 and info['stop_reason']=='observer complete',case+'QEMU termination')
        http=(session/'probes.txt').read_bytes()
        page=(session/'luci.http').read_bytes()
        require(http.startswith(b'HTTP/1.1 200 OK') and page.startswith(b'HTTP/1.1 200 OK'),case+'HTTP status')
        index=http.split(b'\r\n\r\n',1)[1]
        marker=hashlib.sha256(index).hexdigest()
        require(marker in (session/'images.sha256').read_text() and marker in (d/'startup-layout.txt').read_text(),case+'root content')
        require(b'/cgi-bin/luci' in index and b'<form' in page and b'type="password"' in page and b'Login' in page,case+'LuCI login HTML')
        require(len(info['http'])==2 and all(r['exit']==0 and (session/r['file']).stat().st_size==r['raw_bytes'] for r in info['http']),case+'curl')
        for f in ('netstat.txt','ifconfig.txt','ps.txt','sockets.txt'):
            data=(session/f).read_bytes()
            require(data and data in trace,case+f)
        net=(session/'netstat.txt').read_text()
        socks=(session/'sockets.txt').read_text()
        for proto in ('tcp','udp'):
            ports={int(line.split()[3].rsplit(':',1)[-1]) for line in net.splitlines() if line.startswith(proto)}
            proc=set()
            table=None
            for line in socks.splitlines():
                if line.startswith('/proc/net/'):
                    table=line.split('/')[-1].rstrip('6')
                elif table==proto and re.match(r'^\s*\d+:',line) and line.split()[3]==('0A' if proto=='tcp' else '07'):
                    proc.add(int(line.split()[1].rsplit(':',1)[-1],16))
            print(session,proto,sorted(ports),'proc',sorted(proc))
            require(ports==proc,case+proto+' /proc vs netstat')
        require('/uhttpd' in net and ':80 ' in net,case+'uhttpd')
        if session!=d:
            require(b'procd: - init complete -' in (session/'messages.log').read_bytes(),case+'init complete')
            for f in ('messages.log','dmesg.log'):
                raw=(session/f).read_bytes()
                require(len(raw)>100 and raw in trace,case+f)
        print(session, 'PASS', 'PID',info['pid'], 'HTTP port',info['host_port'], 'index',len(index),'bytes, LuCI form present')
    if name=='A':
        for filename in ['boot.log','boot.json','console.log','probes.txt','netstat.txt','luci.http']:
            require((out/filename).read_bytes()==(d/filename).read_bytes(),'top-level '+filename)
print('PASS both variants')
