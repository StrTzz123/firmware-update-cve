#!/usr/bin/env python3
import json, os, re
from pathlib import Path
out=Path(os.environ['OUT'])
print('initial harness:',json.loads((out/'boot.json').read_bytes())['outcome'])
for model in ('ebw','lte'):
    d=out/model
    meta=json.loads((d/'run.json').read_bytes())
    assert meta['qemu_rc']==0 and 'ended' in meta
    print(model,meta['started'],meta['ended'],'QEMU PID',meta['pid'],'exit',meta['qemu_rc'])
    console=(d/'console.log').read_bytes()
    expected=[b'/etc/rc',b'/usr/bin/check',b'/usr/bin/thttpd',b'/usr/bin/stunnel',b'/usr/bin/dnsmasq',
              b'/cramfs squashfs',b'/etc_flash jffs2',b'192.168.1.1',b'RLTE=1' if model=='lte' else b'RSMALL=1']
    for marker in expected:
        assert marker in console,(model,marker)
    assert b'Kernel panic' not in console and b'Requesting system reboot' not in console
    net=(d/'netstat.txt').read_bytes()
    assert net and net.count(b'Active Internet connections')>=2
    for protocol,port in [('tcp',80),('tcp',443),('tcp',53),('udp',53),('udp',67)]:
        assert re.search(fr'^{protocol}\s+\d+\s+\d+\s+\S*:{port}\s'.encode(),net,re.M),(model,protocol,port)
    print('  guest netstat OK, snapshots',net.count(b'Active Internet connections'))
    for name,port in [('early','host_port'),('probes','host_port'),('https','https_host_port')]:
        resp=(d/(name+'.txt')).read_bytes()
        assert meta[name]['rc']==0 and meta[name]['bytes']==len(resp)
        assert resp.startswith(b'HTTP/1.1 401 ') and b'WWW-Authenticate: Basic' in resp
        assert ('127.0.0.1:'+str(meta[port])).encode() in (d/'host-ss.txt').read_bytes()
        print(' ',name,meta[port],resp.splitlines()[0].decode(),len(resp),'bytes')
for name in ('console.log','netstat.txt','probes.txt','https.txt','run.json'):
    assert (out/name).read_bytes()==(out/'ebw'/name).read_bytes()
print('primary copies OK')
