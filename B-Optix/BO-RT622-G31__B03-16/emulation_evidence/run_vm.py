"""Launch a single, isolated virt guest. Keep raw QMP, serial and curl output."""
import json,sys,os,re,signal,time,socket,subprocess as sp,shlex,datetime
from pathlib import Path
D=Path.cwd()
O=Path(__file__).resolve().parent
W=D/'_work'
tag=sys.argv[1]
ip=sys.argv[2] if len(sys.argv)>2 else '192.168.1.1'
net=ip.rsplit('.',1)[0]
qmp=W/'virt.qmp'
qmp.unlink(missing_ok=True)
def path(name,ext='log'):
    return O/f'{name}.{tag}.{ext}'
console=path('console')
diag=path('guest')
lan=f'user,id=lan,restrict=on,net={net}.0/24,host={net}.2,hostfwd=tcp:127.0.0.1:0-{ip}:80,hostfwd=tcp:127.0.0.1:0-{ip}:443'
args=['qemu-system-aarch64','-M','virt','-cpu','cortex-a53','-smp','2','-m','1024','-accel','tcg','-nodefaults','-no-reboot','-display','none','-monitor','none','-kernel',str(W/'linux'),'-initrd',str(W/'virt.cpio'),'-dtb',str(W/'board.dtb'),'-append','console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 rdinit=/lab/init panic=-1 net.ifnames=0','-serial',f'file:{console}','-chardev',f'file,id=diag,path={diag}','-device','virtio-serial-device','-device','virtconsole,chardev=diag','-device','virtio-rng-device','-netdev',lan,'-device','virtio-net-device,netdev=lan,mac=52:54:00:03:16:01','-netdev','hubport,id=wan,hubid=1','-device','virtio-net-device,netdev=wan,mac=52:54:00:03:16:02','-qmp',f'unix:{qmp},server=on,wait=off','-pidfile',str(W/'virt.pid')]
if tag not in ('generic','trial','board'):
    # virtio_mmio enumerates these two NICs in reverse device order on this kernel.
    a=args.index('virtio-net-device,netdev=lan,mac=52:54:00:03:16:01')
    b=args.index('virtio-net-device,netdev=wan,mac=52:54:00:03:16:02')
    args[a],args[b]=args[b],args[a]
if tag=='generic':
    j=args.index('-dtb')
    del args[j:j+2]
path('qemu','cmd').write_text(shlex.join(args)+'\n')
start=time.monotonic()
def log(*items):
    print(datetime.datetime.now().astimezone().isoformat(timespec='seconds'),round(time.monotonic()-start,2),*items,flush=True)
def stop(*args):
    raise SystemExit(130)
for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]:
    signal.signal(sig, stop)
path('probes','txt').write_bytes(b'')
def request(proto,endpoint,label):
    port=ports[80 if proto=='http' else 443]
    url=f'{proto}://127.0.0.1:{port}{endpoint}'
    cmd=['curl','-q','--noproxy','*','-i','-sS','--connect-timeout','3','--max-time','15','--http1.1','-H',f'Host: {ip}','-H','Connection: close']
    if proto=='https': cmd+=['-k']
    cmd+=[url]
    raw=path(label,'raw')
    err=path(label,'stderr')
    with raw.open('wb') as out,err.open('wb') as e:
        rc=sp.run(cmd,stdout=out,stderr=e,timeout=20).returncode
    data=raw.read_bytes()
    line=data.split(b'\r\n',1)[0][:140]
    log(shlex.join(cmd),'exit',rc,'bytes',len(data),line)
    with path('probes','txt').open('ab') as f:
        f.write(('$ '+shlex.join(cmd)+'\n').encode()+data+b'\n'+err.read_bytes()+f'\n[exit {rc}]\n'.encode())
    return rc==0 and line.startswith(b'HTTP/')
def qcmd(name,**kw):
    obj={'execute':name}
    if kw: obj['arguments']=kw
    stream.write(json.dumps(obj).encode()+b'\n')
    while True:
        raw=stream.readline()
        if not raw: raise EOFError()
        packet=json.loads(raw)
        if 'event' not in packet: return packet['return']
vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=path('qemu').open('wb'),stderr=sp.STDOUT)
log('started',vm.pid)
try:
    sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    sock.settimeout(4)
    for _ in range(100):
        if vm.poll() is not None: raise RuntimeError('QEMU exited during setup')
        try: sock.connect(str(qmp)); break
        except (FileNotFoundError,ConnectionRefusedError): time.sleep(0.1)
    stream=sock.makefile('rwb',buffering=0)
    log(stream.readline())
    qcmd('qmp_capabilities')
    listing=qcmd('human-monitor-command',**{'command-line':'info usernet'})
    path('usernet','txt').write_text(listing)
    ports={int(g):int(h) for h,g in re.findall(r'127\.0\.0\.1\s+(\d+)\s+'+re.escape(ip)+r'\s+(80|443)\s+',listing)}
    path('nics','txt').write_text(qcmd('human-monitor-command',**{'command-line':'info network'}))
    log('forwards',ports)
    assert len(ports)==2,listing
    ready=None
    success=False
    while time.monotonic()-start<245 and vm.poll() is None:
        time.sleep(1)
        text=diag.read_bytes()+console.read_bytes()
        if b'Kernel panic' in text: break
        if b'uhttpd' in text and re.search(rb':80\s+\S+\s+LISTEN',text):
            if ready is None:
                ready=time.monotonic()
                log('web listener seen')
            if time.monotonic()-ready>6 and not success:
                if request('http','/','http'):
                    success=True
                    request('http','/cgi-bin/luci','luci')
                    if re.search(rb':443\s+\S+\s+LISTEN',text):
                        request('https','/','https')
                else: break
            if success and time.monotonic()-ready>40:
                request('http','/','recheck')
                break
        if (W/'stop').is_file(): break
    log('end of observations',success)
finally:
    if vm.poll() is None:
        try: qcmd('quit')
        except Exception: pass
        try: vm.wait(5)
        except sp.TimeoutExpired:
            vm.terminate()
            try: vm.wait(5)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
    log('QEMU exit',vm.returncode,'pid',vm.pid)
