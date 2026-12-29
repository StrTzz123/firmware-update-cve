from pathlib import Path
import json,hashlib
o=Path('out')
r=json.loads((o/'run.json').read_text())
web=Path('_work/rootfs/usr/local/modules/web/pages/login.html').read_bytes()
guest=(o/'guest.log').read_bytes().split(b'=== BEGIN final ===\n')[1]
assert b'=== END final ===' in guest
for line in ('/tmp/boot_finished','/tmp/system_ready','/dev/ttyAMA0','/var/www/web/login.html'):
    assert any(s.startswith((b'-',b'c')) and s.endswith(line.encode()) for s in guest.splitlines())
    print('Found in final guest snapshot:',line)
assert b'TLS test file cmp exit=0' in guest
assert not r['remaining_pids']
assert len(r['probes'])==2
assert (o/'netstat.txt').read_bytes()==guest.split(b'=== NETSTAT final ===\n')[1].split(b'=== ENDNET final ===')[0]
print('netstat matches raw guest report')
for g,stem,i in [(80,'probes',0),(443,'probes-https',1)]:
    p=r['port_forwards'][str(g)]
    assert f'127.0.0.1:{p} ' in (o/'host-ss.txt').read_text()
    header,body=(o/(stem+'.txt')).read_bytes().split(b'\r\n\r\n',1)
    assert header.startswith(b'HTTP/1.1 200 OK\r\n')
    assert r['probes'][i]['exit_code']==0 and body==web
    print(f'127.0.0.1:{p} -> {r["guest_ip"]}:{g} GET / 200 OK | body {len(body)} bytes | cmp login.html OK | SHA256 {hashlib.sha256(body).hexdigest()}')
print('Final guest root filesystem runs in memory. Source SHA256 is checked separately.')
