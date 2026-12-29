#!/usr/bin/env python3
"""Verify the captured HTTP messages, including chunk boundaries, against the unpacked firmware."""
import hashlib, json, re, sys
from pathlib import Path
base=Path.home()/'lab_runs/B06-16'
out=Path(__file__).resolve().parent
def parse(file):
    raw=(out/file).read_bytes()
    hdr,payload=raw.split(b'\r\n\r\n',1)
    status=hdr.splitlines()[0]
    print(file,status.decode(),'wire_bytes',len(raw))
    assert status==b'HTTP/1.1 200 OK'
    if b'transfer-encoding: chunked' in hdr.lower():
        buf=bytearray()
        while True:
            line,payload=payload.split(b'\r\n',1)
            n=int(line.split(b';',1)[0],16)
            assert payload[n:n+2]==b'\r\n'
            buf.extend(payload[:n])
            payload=payload[n+2:]
            if n==0: break
        assert payload==b''
        body=bytes(buf)
    else:
        body=payload
        assert int(re.search(rb'(?i)Content-Length: (\d+)',hdr)[1])==len(body)
    print('body_bytes',len(body),'sha256',hashlib.sha256(body).hexdigest())
    assert raw in (out/'probes.txt').read_bytes()
    assert not (out/(file.split('.')[0]+'.stderr')).read_bytes()
    return body
page=parse('index.http')
source=base/'_work/rootfs/www/index.html'
if source.is_file():
    assert source.read_bytes()==page
    print('Index matches original /www/index.html byte for byte.')
assert hashlib.sha256(page).hexdigest()=='f561c88afb0a011001fa2cfb9473b0d037ce8a4f62ec82c4d62f4af2bd40cf75'
assert b'URL=/cgi-bin/luci' in page
login=parse('luci.http')
assert b'Authorization Required' in login and b'action="/cgi-bin/luci"' in login and b'type="password"' in login
print('LuCI login form present. No form submission.')
assert b'System boot complete !!!' in (out/'console.log').read_bytes()
assert b'sys_booting=absent' in (out/'mounts.txt').read_bytes()
assert re.search(rb'(?m)^\s*1\s+.*?/sbin/procd', (out/'ps.txt').read_bytes())
assert re.search(rb'(?m)^tcp\s+.*?:80\s+.*?LISTEN\s+\d+/uhttpd', (out/'netstat.txt').read_bytes())
assert b'inet addr:192.168.1.1 ' in (out/'network.txt').read_bytes()
assert b'reaped pid' in (out/'vm.log').read_bytes()
print('Boot completion, PID 1, guest LAN, HTTP listener, QEMU exit verified.')
profile=json.loads((out/'boot.json').read_bytes())
print('Harness:',profile['outcome'],'host_port',profile.get('host_port'),'HTTP',profile.get('readiness',{}).get('http_status'))
print('PASS')
