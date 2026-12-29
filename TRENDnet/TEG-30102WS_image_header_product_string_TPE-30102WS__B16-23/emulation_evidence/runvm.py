"""One Malta guest, one private HTTP forward, raw serial and HTTP logs."""
import datetime, hashlib, json, os, re, selectors, shlex, signal, socket, subprocess as sp, time
from pathlib import Path
O=Path(__file__).resolve().parent
W=O.parent/'_work'
K=Path.home()/'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
H=O/'http'
H.mkdir(exist_ok=True)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
ip='192.168.0.1'
net=f'user,model=pcnet,restrict=on,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-{ip}:80'
argv=['qemu-system-mipsel','-name','B16-23','-M','malta','-cpu','24Kf','-m','256','-accel','tcg',
      '-display','none','-monitor','none','-serial','stdio','-no-reboot','-nic',net,
      '-kernel',str(K),'-initrd',str(W/'system.cpio.gz'),'-append','console=ttyS0,115200 rdinit=/init rootfstype=ramfs loglevel=7 panic=2']
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
info=dict(start=now(),argv=argv,host='127.0.0.1',host_port=port,guest=ip,guest_port=80,stages=[],probes=[])
def save():
    (O/'run.json').write_text(json.dumps(info,indent=2)+'\n')
def stop(signum,frame):
    raise InterruptedError('signal %s'%signum)
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGHUP,stop)
def probe(stage):
    info['stages'].append(stage)
    with (O/'host-ss.txt').open('ab') as f:
        f.write(f'=== {now()} {stage} ===\n'.encode()); f.flush()
        sp.run(['ss','-lntp','sport','=',':'+str(port)],stdout=f,stderr=sp.STDOUT)
    paths=['/']
    if stage=='custom':
        paths+=['/login.htm','/index.htm','/gc_index.gzip.css','/gj_login.gzip.js','/const_default.js',
                '/fw_upgrade_http_view.js','/fw_upgrade_status_view.js']
    for path in paths:
        tag=stage+'-'+(path[1:] or 'root')
        cmd=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','6','-sSvi',
             '-H','Host: '+ip,'-H','Connection: close','http://127.0.0.1:'+str(port)+path]
        result=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE)
        raw=result.stdout
        (H/(tag+'.http')).write_bytes(raw)
        (H/(tag+'.trace')).write_bytes(result.stderr)
        head,_,body=raw.partition(b'\r\n\r\n')
        report=dict(at=now(),stage=stage,path=path,command=shlex.join(cmd),rc=result.returncode,
                    status=head.split(b'\r\n')[0].decode('latin1'),response_bytes=len(raw),body_bytes=len(body))
        if stage in ('custom','default'):
            src=W/'rootfs/var/www'/('custom' if stage=='custom' else 'hiawatha')/(path[1:] or ('login.htm' if stage=='custom' else 'index.html'))
            if src.is_file():
                report.update(source=str(src.relative_to(W/'rootfs')),body_sha256=hashlib.sha256(body).hexdigest(),
                              source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),matches=(body==src.read_bytes()))
        info['probes'].append(report)
        with (O/'probes.txt').open('ab') as f:
            f.write(('\n=== '+stage+' '+now()+' ===\n$ '+shlex.join(cmd)+'\n').encode()+result.stderr+raw+f'\n[curl exit {result.returncode}]\n'.encode())
        save()
for f in ('host-ss.txt','probes.txt'): (O/f).write_bytes(b'')
with (O/'console.log').open('wb',buffering=0) as log:
    vm=sp.Popen(argv,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.STDOUT,bufsize=0)
    try:
        info['pid']=vm.pid
        save()
        sel=selectors.DefaultSelector()
        sel.register(vm.stdout,selectors.EVENT_READ)
        deadline=time.monotonic()+120
        buf=b''
        while time.monotonic()<deadline:
            if not sel.select(timeout=.3):
                if vm.poll() is not None: break
                continue
            chunk=os.read(vm.stdout.fileno(),65536)
            if not chunk: break
            log.write(chunk)
            buf=(buf+chunk)[-16384:]
            for stage in ['switch','default','custom']:
                if stage not in info['stages'] and ('=== B16: PROBE '+stage+' ===').encode() in buf:
                    probe(stage)
                    vm.stdin.write(b'continue\n')
            if b'=== B16: observation complete' in buf and not info.get('complete'):
                info['complete']=True
                deadline=time.monotonic()+5
        else:
            if not info.get('complete'): info['timeout']=True
    finally:
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        signal.signal(signal.SIGHUP,signal.SIG_IGN)
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=5)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        log.write(vm.stdout.read())
        info.update(end=now(),returncode=vm.wait())
        save()
serial=(O/'console.log').read_bytes()
(O/'netstat.txt').write_bytes(b''.join(re.findall(rb'=== B16: NETSTAT .*?=== B16: END NETSTAT [^\n]*\n',serial,re.S)))
(O/'dmesg.log').write_bytes(serial.partition(b'=== B16: dmesg ===')[2].partition(b'=== B16: END dmesg ===')[0])
print(info['pid'],info['host_port'],info['stages'],info.get('complete'))
for p in info['probes']:
    print(p['stage'],p['path'],p['rc'],p['status'],p.get('matches'))
