"""Check the saved observations from this B093 sample without starting a VM."""
from pathlib import Path
import json,sys,hashlib,re
def inspect(o):
    def b(name):
        return (o/name).read_bytes()
    info=json.loads(b('run.json'))
    assert b('boot.json')==b('boot.log') and json.loads(b('boot.json'))['outcome']=='NoWebDaemon'
    assert b('boot.exit').strip()==b'1'
    assert b'Version 4.12.3' in b('console.log') and b'/bin/init' in b('guest-last.txt')
    assert b('netstat.txt') in b('guest-last.txt') and b('guest-last.txt') in (b('guest.log') or b('console.log'))
    assert all(s.encode() in b('netstat.txt') for s in [':80 ',':443 ','/cherokee-worke'])
    assert b'inet 192.168.76.10/' in b('interfaces.txt')
    assert all(f"127.0.0.1:{h} ".encode() in b('host-ss.txt') for h in info['guest_to_loopback_ports'].values())
    assert b'B09-12 matches: 0' in b('cleanup.txt') and b'sample.fw: OK' in b('cleanup.txt')
    assert b'_work removed' in b('cleanup.txt') and b'exit 0 seconds' in b('vm.log')
    assert b'kernel panic' not in b('console.log').lower()
    assert b'SHA256' in b('https-gcm.log') or b'SHA384' in b('https-gcm.log')
    for name in ['http-root','http-index','http-css','https-gcm']:
        data=b(name+'.raw')
        assert data.startswith(b'HTTP/1.1 200 OK') and data in b('probes.txt'),name
        if name!='http-css': assert b'TrippLite Management Console' in data and b'name="login"' in data
        else: assert hashlib.sha256(data.partition(b'\r\n\r\n')[2]).hexdigest().encode()==b('css.sha256').split()[0]
    assert info['matching_login_bodies'] and info['css_matches_extracted_file']
    if info['mode']=='bash-migrate':
        assert b'sh -n rc=2' in b('guest.log') and b'bash -n rc=0' in b('guest.log')
        assert b'last marker: https.005' in b('guest-last.txt')
        assert b'config.version 0.9' in b('guest-last.txt')
        assert b'line 2313: syntax error' not in b('console.log')
    else:
        assert b'line 2313: syntax error' in b('console.log')
    print('PASS',o,info['mode'],'init, listeners, port mapping, HTTP/HTTPS, CSS, migration observations, cleanup')
for arg in sys.argv[1:] or ['out']:
    inspect(Path(arg))
