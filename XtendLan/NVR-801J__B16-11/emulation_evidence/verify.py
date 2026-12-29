"""Check evidence from these specific B16-11 runs, without changing any raw output."""
from pathlib import Path
import re,json,os,datetime
O=Path(os.environ['O'])
def read(name): return (O/name).read_bytes()
assert read('boot.log')==read('boot.json') and json.loads(read('boot.json'))['outcome']=='NoWebDaemon'
assert read('boot.exit').strip()==b'1'
print('boot.json identical to boot.log; NoWebDaemon, exit 1')
assert read('layout.txt').count(b'ELF Header:')>=6
assert read('partition-checks.txt').count(b'CRC32 matches header True')==5
assert read('cramfs-test.txt').count(b'Everything is Ok')==5
print('5/5 partition payload CRC checks; 5/5 CramFS tests passed')
last_end=None
for prefix,n,rc in [('vendor-',0,None),('initial-',2,28),('',3,56),('detail-',2,56),('app-',2,56)]:
    log=read(prefix+'run.log').decode().splitlines()
    start,end=[datetime.datetime.fromisoformat(x.split()[0]) for x in (log[0],log[-1])]
    assert (last_end is None or last_end<=start) and start<end
    last_end=end
    raw=read(prefix+'console.log')
    assert 'qemu return 0 serial bytes '+str(len(raw)) in log[-1]
    print(prefix or 'main',log[1],start.isoformat(),'to',end.isoformat(),'serial bytes',len(raw))
    if not n: continue
    net=read(prefix+'netstat.txt')
    assert net.count(b'LAB_NET_BEGIN')==net.count(b'LAB_NET_END')==n
    assert raw.count(b'LAB_DIAG_END')==n
    assert read(prefix+'probes.txt').count(f'exit={rc} bytes_stdout=0'.encode())==n
    assert read(prefix+'host-ss.txt').count(('pid='+log[1].split()[1]+',').encode())==n
    for i in range(1,n+1):
        assert not read(prefix+f'get{i}.http')
        assert b'GET / HTTP/1.1' in read(prefix+f'get{i}.curl')
    listeners=re.findall(rb'^tcp\s+\d+\s+\d+\s+([^ ]+).*?LISTEN\s+([0-9]+/\w+)',net,re.M)
    if prefix=='':
        assert len(listeners)==9 and set(v for v,_ in listeners)=={b'0.0.0.0:23',b'0.0.0.0:9527',b'0.0.0.0:9530'}
    print('  snapshots',n,'curl exit',rc,'GET /',n,'responses 0 B; TCP', sorted(set((a.decode(),b.decode()) for a,b in listeners)))
assert b'signal_deliver: sig=11 ' in read('detail-guest.txt')
assert b'LAB_APP_EXIT=139' in read('app-console.log')
print('Sequential VM intervals verified; SIGSEGV and app exit 139 observed.')
