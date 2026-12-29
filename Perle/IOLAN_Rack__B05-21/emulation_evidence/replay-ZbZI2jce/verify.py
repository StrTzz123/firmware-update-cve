"""Verify the original files and the static body byte-for-byte in each successful guest."""
from pathlib import Path
from hashlib import sha256
import json,re
def digest(data): return sha256(data).hexdigest()
out=Path('out')
src=Path('_work/rootfs/usr/www/root/index.html').read_bytes()
assert digest(Path('sample.fw').read_bytes())==(out/'sample.sha256').read_text().split()[0]
print('sample.fw: SHA256 OK')
print('Firmware index.html:',len(src),'bytes SHA256',digest(src))
if (out/'boot.json').exists():
    boot=json.loads((out/'boot.json').read_text())
    assert boot==json.loads((out/'boot.log').read_text())
    print("Harness:",boot['outcome'],boot.get('host_port'),boot.get('readiness'))
    if (out/'harness-curl.txt').exists():
        raw=(out/'harness-curl.txt').read_bytes()
        print('Harness curl:',raw.splitlines()[0],len(raw),'bytes')
        print('Harness body equal to independent curl:',raw.split(b'\r\n\r\n',1)[1]==boot['probes'][0]['resp_head'].encode('latin1').split(b'\r\n\r\n',1)[1])
for name in ('attempt1','with-perleinit','diagnostic','control','.','systemd','systemd-wait','systemd-once','systemd-compat'):
    folder=out/name
    if not (folder/'console.log').exists(): continue
    log=(folder/'run.log').read_text()
    assert 'VM exit' in log, str(folder)
    pid,port=re.search(r'pid (\d+) host_port (\d+)',log).groups()
    print('\n',folder,'pid',pid,'host TCP',port)
    print(' VM final record:',log.splitlines()[-2])
    serial=(folder/'console.log').read_bytes()
    if (folder/'netstat.txt').exists():
        block=(folder/'netstat.txt').read_bytes()
        assert block in serial
        print(' guest:',*[l.decode() for l in block.splitlines() if l.startswith((b'tcp',b'udp'))])
    if (folder/'probes.txt').exists():
        ss=(folder/'host-ss.txt').read_text()
        assert '127.0.0.1:'+port in ss and 'pid='+pid+',' in ss
        r=(folder/'probes.txt').read_bytes()
        if b' 200 ' in r[:30]:
            body=r.split(b'\r\n\r\n',1)[1]
            assert body==src, str(folder)
            print(' GET /:',r.splitlines()[0].decode(),len(body),'bytes, identical to index.html')
        else: print(' GET /:',r[:40])
    err=folder/'webmanager.txt.stderr'
    if err.is_file(): print(' GET /manage.cgi/:',err.read_text().strip())
