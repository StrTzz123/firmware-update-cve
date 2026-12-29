"""Run one VM, log the two UARTs, and send read-only GETs through local forwards."""
import subprocess as sp, os, time, json, socket, shlex, sys, signal, fcntl, re
from pathlib import Path
from datetime import datetime
base=Path.cwd()
work=base/'_work'
out=Path(__file__).resolve().parent
tag=sys.argv[1]
mode=sys.argv[2]
assert re.fullmatch('[a-z0-9_-]+',tag) and mode in ('vendor',)
d=out/tag
lock=open(work/'vm.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
d.mkdir(exist_ok=True)
kernel=Path.home()/'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')
def finish(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,finish)
def get_port():
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    return s
socks={p:get_port() for p in [80,443,81]}
ports={p:s.getsockname()[1] for p,s in socks.items()}
nic='user,model=pcnet,restrict=on,net=192.168.0.0/24,host=192.168.0.2'
for p,h in ports.items():
    nic+=f',hostfwd=tcp:127.0.0.1:{h}-192.168.0.1:{p}'
argv=['qemu-system-mipsel','-name','B15-10-'+tag,'-M','malta','-cpu','24Kf','-m','256','-accel','tcg','-kernel',str(kernel),
      '-initrd',str(work/'boot.cpio.gz'),'-append','console=ttyS0 rdinit=/lab/init rootfstype=ramfs panic=0 loglevel=7 lab.'+mode,
      '-display','none','-monitor','none','-serial','file:'+str(d/'console.log'),'-serial','file:'+str(d/'observer.log'),
      '-nic',nic,'-no-reboot','-pidfile',str(work/'vm.pid')]
(d/'qemu.cmd').write_text(shlex.join(argv)+'\n')
for s in socks.values(): s.close()
t0=time.monotonic()
info=dict(start=now(),tag=tag,mode=mode,host_port=ports[80],guest_to_host=ports,probes=[])
def save():
    (d/'run.json').write_text(json.dumps(info,indent=2)+'\n')
def contents(name):
    p=d/name
    return p.read_bytes() if p.exists() else b''
def probe(p,stage,path='/'):
    if vm.poll() is not None: return
    h=ports[p]
    scheme='https' if p==443 else 'http'
    name=f'{stage}-{p}'
    cmd=['curl','-q','--noproxy','*','-sS','--verbose','--include','--raw','--http1.1','--connect-timeout','2','--max-time','6','-H','Host: 192.168.0.1','-H','Connection: close']
    if p==443: cmd+=['--insecure']
    cmd+=[f'{scheme}://127.0.0.1:{h}{path}']
    (d/(name+'.cmd')).write_text(shlex.join(cmd)+'\n')
    start=now()
    with open(d/(name+'.raw'),'wb') as raw, open(d/(name+'.stderr'),'wb') as err:
        r=sp.run(cmd,stdout=raw,stderr=err)
    b=contents(name+'.raw')
    info['probes'].append(dict(start=start,guest_port=p,command=name+'.cmd',curl_exit=r.returncode,bytes=len(b),first_line=b.split(b'\r\n')[0][:100].decode('latin1')))
    save()
def wait_marker(marker,limit):
    while time.monotonic()-t0<limit and vm.poll() is None:
        if marker in contents('observer.log'): return True
        if b'Kernel panic' in contents('console.log'):
            time.sleep(1)
            break
        time.sleep(.3)
    return False
with open(d/'qemu.log','wb') as err:
    vm=sp.Popen(argv,stdin=sp.DEVNULL,stdout=err,stderr=err,pass_fds=(lock.fileno(),))
    try:
        info['pid']=vm.pid
        save()
        print(tag,vm.pid,ports,flush=True)
        if wait_marker(b'[B15] done 1',40):
            probe(80,'early')
        if wait_marker(b'[B15] done 2',95):
            probe(80,'middle')
        reached=wait_marker(b'[B15] done 3',142)
        info['snapshot3']=reached
        with open(d/'host-ss.txt','wb') as dst:
            sp.run(['ss','-lntp','( '+' or '.join('sport = :'+str(h) for h in ports.values())+' )'],stdout=dst,stderr=sp.STDOUT)
        if vm.poll() is None and b'Kernel panic' not in contents('console.log'):
            for p in ports: probe(p,'final')
            if b'Location: /wizard/index-wizard.html\r\n' in contents('final-80.raw'):
                probe(80,'wizard','/wizard/index-wizard.html')
            wait_marker(b'[B15] end',155)
            time.sleep(1)
        logs=contents('observer.log')
        tables=re.findall(rb'\[B15\] netstat \d\r?\n(.*?)\[B15\] done \d',logs,re.S)
        if tables: (d/'netstat.txt').write_bytes(tables[-1])
    finally:
        info['stopped_by_runner']=vm.poll() is None
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        info.update(end=now(),elapsed=round(time.monotonic()-t0,2),qemu_exit=vm.returncode)
        save()
        print(info,flush=True)
