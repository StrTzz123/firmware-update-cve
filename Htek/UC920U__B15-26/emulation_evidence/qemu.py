import os,shlex,signal,socket,subprocess as sp,sys,time,json,datetime
from pathlib import Path
base=Path.cwd(); work=base/'_work'; run=base/'out'/sys.argv[1]
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def log(msg):
    with (run/'events.log').open('a') as f: print(now(),msg,file=f)
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','768','-accel','tcg',
     '-nodefaults','-display','none','-monitor','none','-no-reboot','-serial','file:'+str(run/'console.log'),
     '-kernel',str(kernel),'-initrd',str(work/'boot.cpio.gz'),'-pidfile',str(work/'vm.pid'),
     '-append','console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7',
     '-netdev',f'user,id=lan,restrict=on,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80',
     '-device','virtio-net-device,netdev=lan,mac=52:54:00:15:26:01','-device','virtio-rng-device',
     '-chardev','file,id=report,path='+str(run/'observation.log'),'-device','virtio-serial-device,id=vserial',
     '-device','virtserialport,chardev=report,name=lab.report,nr=1']
if sys.argv[1] not in ('baseline','serial','tmpfs'):
    cmd[cmd.index('-append')+1]+=' disable_css=on'
if sys.argv[1] in ('framebuffer','simplefb','romres','compat','compat-wire','compat-http'):
    cmd.extend(['-dtb',str(work/'display.dtb')])
(run/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
(run/'events.log').write_text('')
def interrupt(*args): raise KeyboardInterrupt
for sig in (signal.SIGTERM, signal.SIGHUP): signal.signal(sig,interrupt)
def snapshot():
    f=run/'observation.log'
    if not f.exists() or not f.stat().st_size: f=run/'console.log'
    return f.read_bytes() if f.exists() else b''
def get(path,tag):
    c=['curl','-q','--noproxy','*','--http1.1','-vi','--max-time','6','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}'+path]
    log(shlex.join(c))
    with (run/(tag+'.txt')).open('wb') as stdout,(run/(tag+'.stderr')).open('wb') as stderr:
        r=sp.run(c,stdout=stdout,stderr=stderr)
    log(f'{tag} curl exit={r.returncode}')
    return (run/(tag+'.txt')).read_bytes()
with (run/'qemu.log').open('wb') as f:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT)
    try:
        log(f'pid={p.pid} 127.0.0.1:{port} -> 192.168.0.1:80')
        start=time.monotonic()
        while time.monotonic()-start<150 and p.poll() is None:
            if b'=== done ===' in snapshot(): break
            time.sleep(.5)
        if p.poll() is None:
            with (run/'ss_host.txt').open('wb') as ss:
                sp.run(['ss','-lntp','sport','=',':'+str(port)],stdout=ss,stderr=sp.STDOUT)
            if f'pid={p.pid},'.encode() not in (run/'ss_host.txt').read_bytes(): raise RuntimeError('forward not owned by this QEMU')
            resp=get('/','probes')
            if b'content.cgi' in resp: get('/content.cgi','content')
            if sys.argv[1]=='compat-wire' and b'content.cgi' in resp:
                req=(b'GET /content.cgi HTTP/1.1\r\nHost: 192.168.0.1\r\n'
                     b'User-Agent: curl/8.18.0\r\nAccept: */*\r\nConnection: close\r\n\r\n')
                (run/'request.raw').write_bytes(req)
                data=bytearray()
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=6) as sock:
                        sock.sendall(req)
                        while True:
                            chunk=sock.recv(65536)
                            if not chunk: break
                            data.extend(chunk)
                    log('raw GET /content.cgi EOF')
                except OSError as exc:
                    log('raw GET /content.cgi '+repr(exc))
                (run/'response.raw').write_bytes(data)
                log(f'raw response bytes={len(data)}')
                time.sleep(.5)
        else:
            log('Exited before probe')
    finally:
        if p.poll() is None:
            log('SIGTERM to this QEMU')
            p.terminate()
            try: p.wait(timeout=6)
            except sp.TimeoutExpired: p.kill();p.wait()
        log(f'pid={p.pid} reaped exit={p.returncode}')
        raw=snapshot(); parts=raw.split(b'=== netstat ===\n')[1:]
        (run/'netstat.txt').write_bytes(b''.join(x.split(b'=== end netstat ===')[0] for x in parts))
        if b'=== dmesg ===\n' in raw: (run/'dmesg.log').write_bytes(raw.split(b'=== dmesg ===\n')[-1].split(b'=== done ===')[0])
print((run/'events.log').read_text())
