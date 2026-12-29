"""Single QEMU instance, second UART for read-only observations, loopback-only GETs."""
from pathlib import Path
import os,sys,time,socket,json,subprocess as sp,shlex,hashlib,re,datetime,signal
w=Path(os.environ['W'])
o=Path(os.environ['O'])/sys.argv[1]
o.mkdir(exist_ok=True)
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def note(msg):
    with (o/'timing.txt').open('a') as f: print(now(),msg,file=f,flush=True)
def stop(signum,frame): raise SystemExit(128+signum)
for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
with socket.socket() as a, socket.socket() as b:
    a.bind(('127.0.0.1',0)); b.bind(('127.0.0.1',0))
    fw={80:a.getsockname()[1],443:b.getsockname()[1]}
diag=o/'diagnostics.log'
lan='user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24'+''.join(',hostfwd=tcp:127.0.0.1:%d-10.0.2.15:%d'%(host,guest) for guest,host in fw.items())
argv=['/usr/bin/qemu-system-mipsel','-name','B03-30-E12','-M','malta','-cpu','24Kf','-m','256','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','file:'+str(o/'console.log'),'-serial','file:'+str(diag),'-kernel',os.environ['KERNEL'],'-initrd',str(w/'guest.cpio'),'-append','console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs panic=-1 loglevel=7','-netdev',lan,'-device','pcnet,netdev=lan,mac=52:54:00:03:30:01','-pidfile',str(w/'current.pid')]
(o/'qemu-argv.txt').write_text(shlex.join(argv)+'\n')
meta={'guest_ip':'10.0.2.15','port_forwards':fw,'started':now(),'probes':[]}
start=time.monotonic()
def diagnostic(): return diag.read_bytes() if diag.exists() else b''
def fetch(tag,port,path):
    uri=('https' if port==443 else 'http')+'://127.0.0.1:'+str(fw[port])+path
    cmd=['/usr/bin/curl','-q','--noproxy','*','--connect-timeout','2','--max-time','6','--http1.1','--silent','--show-error','--include','--raw','-H','Connection: close']
    if port==443: cmd+=['--insecure']
    cmd.append(uri)
    note(shlex.join(cmd))
    r=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE)
    (o/(tag+'.http')).write_bytes(r.stdout)
    (o/(tag+'.stderr')).write_bytes(r.stderr)
    with (o/'probes.txt').open('ab') as f:
        f.write(('$ '+shlex.join(cmd)+'\n').encode()+r.stdout+r.stderr+('\n[exit %d]\n\n'%r.returncode).encode())
    body=r.stdout.partition(b'\r\n\r\n')[2]
    m={'name':tag,'url':uri,'exit':r.returncode,'status':r.stdout.partition(b'\r\n')[0][:110].decode('latin1'),'bytes':len(r.stdout),'body_size':len(body),'body_sha256':hashlib.sha256(body).hexdigest()}
    if path=='/': m['matches_firmware_index']=(body==(w/'rootfs/app/resources/www/htdocs/index.html').read_bytes())
    meta['probes'].append(m)
    note('%s exit=%d %s'%(tag,r.returncode,m['status']))
    return body
def observe():
    with (o/'host-ss.txt').open('wb') as f: sp.run(['/usr/bin/ss','-lntp'],stdout=f,stderr=sp.STDOUT)
    body=fetch('http-root',80,'/')
    fetch('https-root',443,'/')
    if b'fcgi/do?id=1' in body:
        fetch('http-landing',80,'/fcgi/do?id=1')
(o/'probes.txt').write_bytes(b'')
note('start')
with (o/'qemu.stderr').open('wb') as err:
    p=sp.Popen(argv,stdin=sp.DEVNULL,stdout=err,stderr=err)
    try:
        meta['pid']=p.pid
        note('qemu pid=%d'%p.pid)
        sent=False
        while p.poll() is None and time.monotonic()-start<75:
            d=diagnostic()
            if not sent and b'=== READY ===' in d:
                note('READY')
                observe()
                sent=True
            if b'=== DONE ===' in d:
                note('DONE')
                break
            time.sleep(.3)
        meta['exit_before_stop']=p.poll()
        if not sent and p.poll() is None: observe()
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=5)
            except sp.TimeoutExpired:
                p.kill(); p.wait()
        meta['qemu_exit']=p.returncode
        meta['finished']=now()
        note('reaped qemu pid=%d rc=%d'%(p.pid,p.returncode))
        data=diagnostic()
        for phase in ('STOCK','LAN','FINAL','WEB'):
            sep=b'=== '+phase.encode()+b' NET '
            body=data.partition(sep+b'BEGIN ===')[2].partition(sep+b'END ===')[0].lstrip(b'\r\n')
            if body:
                (o/('netstat-'+phase.lower()+'.txt')).write_bytes(body)
                (o/'netstat.txt').write_bytes(body)
        dm=data.partition(b'=== DMESG BEGIN ===')[2].partition(b'=== DMESG END ===')[0].lstrip(b'\r\n')
        if dm: (o/'dmesg.log').write_bytes(dm)
        meta['observer_done']=b'=== DONE ===' in data
        (o/'result.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(json.dumps(meta,indent=2))
