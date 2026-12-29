"""One foreground ARM guest. Keep the host forwards local and stop only this child."""
import os,sys,pathlib,subprocess as sp,time,signal,datetime,socket,json,shlex,re
from contextlib import ExitStack
P=pathlib.Path
base=P(os.environ['BASE'])
work=base/'_work'
name=sys.argv[1]
assert re.fullmatch(r'[a-z0-9-]+',name)
duration=int(sys.argv[2])
dest=P(os.environ.get('OUT',base/'out'))/name
dest.mkdir(exist_ok=True)
os.chdir(base)
def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def record(t):
    print(stamp(),t,flush=True)
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
    signal.signal(sig,stop)
def guest_ports():
    with ExitStack() as stack:
        mapping={}
        for gport in (80,443):
            s=stack.enter_context(socket.socket())
            s.bind(('127.0.0.1',0))
            mapping[gport]=s.getsockname()[1]
        return mapping
def save(v,p):
    (dest/p).write_text(json.dumps(v,indent=2)+'\n')
prior=sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE,text=True).stdout
if str(work)+'/' in prior:
    raise SystemExit('Another QEMU in this workspace is still running.')
ports=guest_ports()
save(ports,'ports.json')
net='user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,dhcpstart=192.168.1.15'
for g,h in ports.items():
    net+=f',hostfwd=tcp:127.0.0.1:{h}-192.168.1.1:{g}'
args=['qemu-system-arm','-name','B08-03-'+name,'-accel','tcg','-M','virt,highmem=off','-cpu','cortex-a15',
      '-smp','2','-m','768M','-nodefaults','-display','none','-monitor','none','-no-reboot',
      '-pidfile',str(work/'vm.pid'),'-kernel',os.environ['KDIR']+'/vmlinuz-6.1.0-50-armmp',
      '-initrd',str(work/f'boot-{name}.cpio.gz'),
      '-append','console=ttyAMA0,115200 rdinit=/lab/entry.sh rootfstype=ramfs loglevel=7 panic=-1 net.ifnames=0',
      '-serial','file:'+str(dest/'console.log'),
      '-device','virtio-serial-device,id=vs','-chardev',f'file,id=diag,path={dest}/guest.log',
      '-device','virtserialport,chardev=diag,name=lab.diag','-device','virtio-rng-device',
      '-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:08:03:01']
if name!='stock':
    for i in range(1,6):
        args+=['-netdev',f'hubport,id=stub{i},hubid={i}','-device',f'virtio-net-device,netdev=stub{i},mac=52:54:00:08:03:{16+i:02x}']
(dest/'qemu.argv').write_text(shlex.join(args)+'\n')
def probe(vm,group,port,path='/'):
    if vm.poll() is not None: return
    scheme='https' if port==443 else 'http'
    tag=group+'-'+scheme
    raw=dest/(tag+'.raw')
    err=dest/(tag+'.stderr')
    cmd=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','8','-isS',
         '-H','Host: 192.168.1.1','-H','Connection: close']
    if scheme=='https': cmd+=['--insecure']
    cmd+=[f'{scheme}://127.0.0.1:{ports[port]}{path}']
    with raw.open('wb') as out, err.open('wb') as e:
        rc=sp.run(cmd,stdout=out,stderr=e).returncode
    with (dest/'probes.txt').open('ab') as log:
        log.write(f'\n### {stamp()} {tag}\n$ {shlex.join(cmd)}\n'.encode())
        log.write(raw.read_bytes())
        log.write(b'\n'+err.read_bytes()+f'\n[curl exit {rc}]\n'.encode())
    record(f'{tag} exit={rc} bytes={raw.stat().st_size}')
def readlog(filename):
    f=dest/filename
    return f.read_bytes() if f.exists() else b''
(dest/'probes.txt').write_bytes(b'')
with (dest/'qemu.stderr').open('wb') as e:
    vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=e)
    start=time.monotonic()
    try:
        record(f'launched pid={vm.pid}, forwards={ports}')
        checked=False
        pages_checked=False
        while vm.poll() is None and time.monotonic()-start<duration:
            time.sleep(1)
            if not checked and b':80 ' in readlog('guest.log') and b'LISTEN' in readlog('guest.log'):
                probe(vm,'first',80)
                checked=True
            if name=='full' and not pages_checked and checked and time.monotonic()-start>=145 and vm.poll() is None:
                with (dest/'ui-check.log').open('wb') as ui:
                    sp.run(['bash', str(base/'out'/'ui-check.sh')],stdout=ui,stderr=ui,env=dict(os.environ,OUT=str(dest.parent)))
                pages_checked=True
            if b'Kernel panic' in readlog('console.log'): break
        if vm.poll() is None:
            probe(vm,'root',80)
            probe(vm,'root',443)
        else: record('guest already exited')
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(8)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        record(f'reaped pid={vm.pid} returncode={vm.returncode} elapsed={time.monotonic()-start:.1f}s')
        blocks=re.findall(rb'=== NETSTAT ===\r?\n(.*?)=== END NETSTAT ===', readlog('guest.log') or readlog('console.log'),re.S)
        if blocks:
            (dest/'netstat.txt').write_bytes(blocks[-1])
        else: record('no complete netstat block in guest.log')

