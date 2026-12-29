#!/usr/bin/env python3
"""Run once on Tsinghua, with paths based on the lab directory. No host root required."""
import datetime, gzip, hashlib, json, os, re, shlex, signal, socket, stat, subprocess as sp, sys, time
from pathlib import Path
base = Path.cwd()
variant = sys.argv[1]
assert variant in ("A", "B")
out = base/'out'
work = base/'_work'
d = out/variant
extra = sys.argv[2:] == ['--messages']
if extra:
    d = d/'recheck'
    d.mkdir(exist_ok=True)
w = work/variant
root = w/'rootfs'
q = Path.home()/'IotAgentQemu'
kernels = Path.home()/'datasets/kernels'
kernel = kernels/'vmlinux-4.19.0-21-4kc-malta'
mods = kernels/'malta_419_modules'
sys.path.insert(0,str(q))
from experiments.mvp_guardrailed_harness.vm_substrate import _NewcWriter, _CpioEntry, compile_guest_busd
initrd = w/'vendor.cpio.gz'
helper = compile_guest_busd('mipsel',work)
with open(initrd,'wb') as fp, gzip.GzipFile(filename='',mode='wb',compresslevel=2,mtime=0,fileobj=fp) as gz:
    cw = _NewcWriter(gz)
    cw.add(_CpioEntry('.',stat.S_IFDIR|0o755))
    for f in sorted(root.rglob('*')):
        mode = f.lstat().st_mode
        data = b''
        if stat.S_ISLNK(mode):
            data = os.fsencode(os.readlink(f))
        elif stat.S_ISREG(mode):
            data = f.read_bytes()
        elif not stat.S_ISDIR(mode):
            raise ValueError(f)
        cw.add(_CpioEntry(f.relative_to(root).as_posix(),mode,data))
    for name,major,minor in [('console',5,1),('null',1,3),('ttyS0',4,64),('ttyS1',4,65)]:
        cw.add(_CpioEntry('dev/'+name,stat.S_IFCHR|0o600,rdev=os.makedev(major,minor)))
    for name,src,mode in [('start',out/'start.sh',0o755),('observe',out/('observe-log.sh' if extra else 'observe.sh'),0o755),('busd',helper,0o755),
                          ('mii.ko',mods/'mii.ko',0o644),('pcnet32.ko',mods/'pcnet32.ko',0o644)]:
        cw.add(_CpioEntry('lab/'+name,stat.S_IFREG|mode,src.read_bytes()))
    cw.finish()
with open(d/'images.sha256','w') as f:
    for p in [kernel,mods/'mii.ko',mods/'pcnet32.ko',helper,initrd,root/'www/index.html']:
        print(hashlib.sha256(p.read_bytes()).hexdigest(),p,file=f)
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
tty=d/'observer.log'
con=d/'console.log'
for f in [tty,con]:
    f.write_bytes(b'')
cmd=['qemu-system-mipsel','-name','B06-15-TR321-'+variant,'-no-user-config','-M','malta','-cpu','24Kf','-m','256','-accel','tcg',
     '-kernel',str(kernel),'-initrd',str(initrd),'-append','console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs panic=0 loglevel=7',
     '-display','none','-monitor','none','-serial','file:'+str(con),'-serial','file:'+str(tty),'-no-reboot',
     '-nic','user,model=pcnet,restrict=on,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:%d-192.168.1.1:80'%port,
     '-pidfile',str(w/'qemu.pid')]
(d/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
meta={'variant':variant,'start':now(),'host_port':port,'guest':'192.168.1.1:80','http':[]}
def save():
    (d/'full.json').write_text(json.dumps(meta,indent=2)+'\n')
def interrupt(signum,frame):
    raise SystemExit(128+signum)
for sig in [signal.SIGHUP,signal.SIGTERM]:
    signal.signal(sig,interrupt)
def probe(path,name):
    args=['curl','-q','--noproxy','*','-sS','--http1.1','--raw','-i','--connect-timeout','3','--max-time','12','-H','Host: 192.168.1.1','-H','Connection: close','http://127.0.0.1:%d%s'%(port,path)]
    with open(d/(name+'.stderr'),'wb') as err,open(d/name,'wb') as fd:
        c=sp.run(args,stdout=fd,stderr=err,timeout=17)
    data=(d/name).read_bytes()
    rec={'path':path,'time':now(),'file':name,'cmd':shlex.join(args),'exit':c.returncode,'raw_bytes':len(data),'status':data.partition(b'\r\n')[0][:96].decode('latin1')}
    if path=='/':
        rec['body_equals_index']=data.partition(b'\r\n\r\n')[2]==(root/'www/index.html').read_bytes()
    meta['http'].append(rec)
    save()
    print(variant,rec,flush=True)
with open(d/'qemu.stderr','wb') as log:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=log)
    t=time.monotonic()
    try:
        meta['pid']=p.pid
        save()
        print(variant,p.pid,port,now(),flush=True)
        while time.monotonic()-t<102:
            if p.poll() is not None:
                meta['stop_reason']='guest exited'
                break
            a=tty.read_bytes()
            if b'@@CURL' in a and not meta['http']:
                meta['sample_s']=round(time.monotonic()-t,2)
                probe('/','probes.txt')
                if meta['http'][0]['body_equals_index'] and b'/cgi-bin/luci' in (root/'www/index.html').read_bytes():
                    probe('/cgi-bin/luci','luci.http')
            if b'@@DONE' in a:
                meta['stop_reason']='observer complete'
                break
            if b'Kernel panic' in con.read_bytes():
                time.sleep(2)
                meta['stop_reason']='kernel panic'
                break
            time.sleep(0.4)
        else:
            meta['stop_reason']='observation timeout'
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(8)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        meta.update(end=now(),qemu_exit=p.returncode,elapsed_s=round(time.monotonic()-t,2))
        save()
        print(variant,meta.get('stop_reason'),p.returncode,now(),flush=True)
raw=tty.read_bytes()
for k,f in [('NETSTAT','netstat.txt'),('IFCONFIG','ifconfig.txt'),('PS','ps.txt'),('SOCKETS','sockets.txt'),('SYSLOG','messages.log' if extra else 'syslog.txt'),('DMESG','dmesg.log')]:
    m=re.search(rb'(?m)^@@'+k.encode()+rb'\r?\n(.*?)(?=^@@[A-Z_]+\r?$)',raw,re.S)
    if m:
        (d/f).write_bytes(m[1])
