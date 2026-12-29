from pathlib import Path
import os, json, re
o=Path(os.environ['O'])
r=Path(os.environ['W'])/'rootfs'
info=json.loads((o/'result.json').read_text())
assert info['observer_done'] and info['exit_before_stop'] is None
raw=(o/'diagnostics.log').read_bytes()
assert b'=== FINAL ===' in raw and b'=== DMESG END ===' in raw
assert b'rootfs /etc rootfs ro' in raw and b'rootfs /app rootfs ro' in raw
assert re.search(rb'\s1\s+root\s+.*\binit\r?\n',raw)
print('OK: PID 1 init, /etc and /app read-only, final diagnostic record')
net=(o/'netstat.txt').read_text()
for addr,pid in [('0.0.0.0:80','lighttpd'),('0.0.0.0:443','lighttpd'),('127.0.0.1:9000','fcgiserver.fcgi'),('127.0.0.1:9001','onvif.fcgi'),('127.0.0.1:9002','api.fcgi')]:
    assert any(addr in row.split() and 'LISTEN' in row and '/'+pid in row for row in net.splitlines()),addr
    print('OK:',addr,pid)
for tag in ['http-root','https-root','http-landing']:
    b=(o/(tag+'.http')).read_bytes()
    headers,sep,body=b.partition(b'\r\n\r\n')
    assert sep and headers.startswith(b'HTTP/1.1 200 OK')
    assert int(re.search(rb'(?i)content-length: *(\d+)',headers)[1])==len(body)
    if tag.endswith('root'):
        assert body == (r/'app/resources/www/htdocs/index.html').read_bytes()
        print('OK:',tag,'HTTP 200, byte-for-byte index.html match, bytes',len(body))
    else:
        assert b'<title>Door Phone</title>' in body and b'LoginTable' in body
        print('OK:',tag,'HTTP 200, Door Phone login, bytes',len(body))
