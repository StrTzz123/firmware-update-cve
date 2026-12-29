"""Verify the saved observations for B04-18 without starting another VM."""
import hashlib, io, json, sys, tarfile, zipfile
from pathlib import Path
o = Path(sys.argv[1]).resolve()
run = Path(__file__).resolve().parents[1]
def check(passed, label):
    print(('OK   ' if passed else 'FAIL ') + label)
    if not passed:
        raise SystemExit(1)
check(hashlib.sha256((run/'sample.fw').read_bytes()).hexdigest() == (run/'out/sample.sha256').read_text().split()[0], 'sample.fw SHA256')
check(json.loads((o/'boot.json').read_text())['outcome']=='UnsupportedArch' and (o/'boot.json').read_bytes()==(o/'boot.log').read_bytes(), 'helper outcome and JSON copy')
for n in ('target','3800D'):
    for suffix in ('','.raw','.fixed'):
        base = n+suffix
        check(all((o/(base+'.scif'+k+'.log')).stat().st_size == 0 for k in ('0','1')),base+' original kernel silent on both serial ports')
for f in (o/'secondary',o):
    r = json.loads((f/'result.json').read_text())
    tag = r['package']
    serial = (f/'console.log').read_bytes()
    check(r['qemu_exit']==0 and r['guest_done'] and not r['kernel_unpack_error'] and b'reboot: Power down' in serial, tag+' replacement Linux boot and poweroff')
    check(b'Unable to find stsys device' in (f/'main.log').read_bytes(),tag+' vendor hardware error preserved')
    for row in (f/'guest-files.sha256').read_text().splitlines()[::2]:
        check(row.split()[0].encode() in serial,tag+' guest digest '+row.split('/')[-1])
check(b'5200p.bin rc=139' in (o/'secondary/console.log').read_bytes(), 'secondary main rc=139')
check(b'CB7102.bin rc=0' in serial and b'Unable to initialize stbuffer' in serial,'main rc=0 despite stbuffer failure')
check(b'0.0.0.0:80 ' in (o/'netstat.txt').read_bytes() and '127.0.0.1:'+str(r['host_port']) in (o/'host-ss.txt').read_text(), 'guest port 80 and loopback forward')
check(len(r['probes'])==7,'seven recorded GET requests')
with zipfile.ZipFile(run/'sample.fw') as z, tarfile.open(fileobj=io.BytesIO(z.read('target.tgz')),mode='r:gz') as t:
    for p in r['probes']:
        raw=(o/p['raw']).read_bytes()
        headers,sep,body=raw.partition(b'\r\n\r\n')
        path=p['request'].split()[1]
        check(p['curl_exit']==0 and len(raw)==p['response_bytes'] and sep and hashlib.sha256(body).hexdigest()==p['raw_body_sha256'],path+' raw response')
        if path.startswith('/cgi-bin/'):
            check(headers.startswith(b'HTTP/1.1 401 ') and b'WWW-Authenticate: Basic' in headers, 'Basic authentication challenge')
        else:
            name='target/web/apache/htdocs/'+('index.html' if path=='/' else path[1:])
            check(headers.startswith(b'HTTP/1.1 200 ') and body==t.extractfile(name).read(),path+' 200, identical to sample')
