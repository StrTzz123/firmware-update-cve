"""Compare run artifacts with the supplied sample's unpacked index, before cleanup."""
from pathlib import Path
import json,os,hashlib
o=Path(os.environ['B10_OUT'])
base=Path(os.environ.get("B10_BASE",str(o.parent)))
ref=(base/'_work/fs/4294967295/rootfs/webroot/index.html').read_bytes()
def ck(name,test):
    if not test: raise ValueError(name)
    print('OK',name)
def js(f):
    return json.loads((o/f).read_bytes())
ck('SHA256(sample.fw)',hashlib.sha256((base/'sample.fw').read_bytes()).hexdigest()==(o/'sample.sha256').read_text().split()[0])
ck('first run JSON equals tool stdout',js('boot.json')==js('boot.log'))
for f in ['boot.json','observed.json']:
    doc=js(f)
    r=doc['probes'][0]
    ck(f+' boot',doc['outcome']=='ReachOK' and doc['readiness']['http_status']==200)
    ck(f+' GET / matches webroot/index.html',r['resp_head'].encode('latin1').partition(b'\r\n\r\n')[2]==ref)
for f in ['harness/root.http','post/root-8080.http']:
    data=(o/f).read_bytes()
    ck(f+' 200 and exact body',data.startswith(b'HTTP/1.0 200 ') and data.partition(b'\r\n\r\n')[2]==ref)
for f in ['harness/top.http','post/top-8080.http']:
    data=(o/f).read_bytes()
    ck(f+' 401 with Basic challenge',data.startswith(b'HTTP/1.0 401 ') and b'WWW-Authenticate: Basic' in data)
for tag in ['normal','storage','post']:
    log=(o/tag/'console.log').read_bytes()
    net=(o/tag/'netstat.txt').read_bytes()
    ck(tag+' rcS and sample 3',b'leaving /etc/rc.d/S099local' in log and b'=== END SAMPLE 3 ===' in log)
    ck(tag+' portmap 111',net.count(b':111 ')==2 and net.count(b'/portmap')==2)
    ck(tag+' httpd as recorded',(b'/httpd' in net)==(tag=='post'))
    ck(tag+' QEMU exited',js(tag+'/run.json')['exit']==0)
ck('storage XGUI exit recorded',b'LAB XGUI exit=1' in (o/'storage/console.log').read_bytes())
ck('POST tcp 8080',b':8080 ' in (o/'post/netstat.txt').read_bytes())
ck('POST console copy',(o/'console.log').read_bytes()==(o/'post/console.log').read_bytes())
ck('POST netstat copy',(o/'netstat.txt').read_bytes()==(o/'post/netstat.txt').read_bytes())
ck('POST curl streams',(o/'probes.txt').read_bytes()==(o/'post/root-8080.http').read_bytes()+(o/'post/top-8080.http').read_bytes())
print('index.html',len(ref),'bytes',hashlib.sha256(ref).hexdigest())
