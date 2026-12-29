#!/usr/bin/env python3
"""Cross-check the complete runs against their raw captures. Run after stopping B10-12."""
import hashlib, json, re, sys
from pathlib import Path
import xml.etree.ElementTree as ET
base=Path(__file__).resolve().parent
sample=base.parent/'sample.fw'
sha=hashlib.sha256(sample.read_bytes()).hexdigest()
assert not (base.parent/'_work').exists()
print('sample SHA-256:',sha)
runs=[base]+[Path(s) for s in sys.argv[1:]]
for root in runs:
    def read(name):
        return (root/name).read_bytes()
    for stage in ('before','after'):
        assert read('sample.'+stage+'.sha256').decode().split()[0]==sha
    assert b'-name B10-12-' not in read('qemu.after.txt')
    assert read('boot.log') == read('boot.json')
    assert json.loads(read('boot.json'))['outcome']=='NoWebDaemon'
    assert b'No inittab file found' in read('console.init.log')
    con=read('console.log')
    for s in (b'INIT: Entering runlevel: 3', b'libaacs.so => not found', b'libbdplus.so => not found',
              b'bdpprog exit=127', b'=== FINAL ==='):
        assert s in con, s
    assert b'QEMU reaped' in read('run.log')
    raw=read('netstat.txt')
    assert raw==b''.join(re.findall(rb'=== netstat [^\r\n]+.*?=== end netstat [^\r\n]+[\r\n]*',con,re.S))
    latest=raw.split(b'=== netstat later ===')[-1]
    for s in (b'127.0.0.1:58530',b'127.0.0.1:55050', b'239.255.255.250:1900',b'0.0.0.0:4096'):
        assert s in latest
    meta=json.loads(read('manual.json'))
    print(root.name,read('start.txt').strip().decode(),read('end.txt').strip().decode())
    print('Guest -> 127.0.0.1 port',meta['port_forwards'])
    ok=False
    assert len(meta['probes'])==5
    for p in meta['probes']:
        path=p['path']
        port=p['guest_port']
        name='get-'+str(port)+'-'+(path[1:] or 'root')
        response=read(name+'.http')
        trace=read(name+'.curl')
        assert len(response)==p['stdout_bytes'] and response.startswith(p['status'].encode())
        assert trace+response in read('probes.txt')
        assert ('127.0.0.1:'+str(p['host_port'])).encode() in read('host-ss.txt')
        if port==80:
            assert not response and p['curl_exit']==56 and b'Connection reset by peer' in trace
            continue
        assert ('0.0.0.0:'+str(port)).encode() in latest
        if p['status']=='HTTP/1.1 200 OK':
            assert path=='/dd.xml' and port!=4096
            header,body=response.split(b'\r\n\r\n',1)
            assert b'Application-URL: http://10.0.2.15:4096/apps/' in header
            device=ET.fromstring(body)
            assert device.findtext('.//{*}deviceType')=='urn:schemas-upnp-org:device:tvdevice:1'
            print('XML OK',port,len(response),device.findtext('.//{*}UDN'))
            ok=True
        else:
            assert p['status']=='HTTP/1.1 404 Not Found'
    assert ok
    print('PASS')
