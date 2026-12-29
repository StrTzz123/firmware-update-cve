"""Run one disposable ARM virt guest, capture boot, guest sockets and local HTTP."""
import os,signal,subprocess as sp,sys,time,shlex,json,socket,re
from datetime import datetime
from pathlib import Path
W=Path(os.environ['W'])
O=Path(os.environ['O'])
D=O/sys.argv[1]
D.mkdir(exist_ok=True)
def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')
def contents(p):
    return p.read_bytes() if p.exists() else b''
def qemus():
    lines=sp.run(['pgrep','-a','qemu-system'],capture_output=True).stdout.splitlines()
    return [l.decode(errors='replace') for l in lines if os.fsencode(W)+b'/' in l]
if qemus():
    raise SystemExit('An instance in _work already exists')
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
cons=D/'console.log'
obs=D/'observation.log'
guest='192.168.0.1'
args=['/usr/bin/qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','768','-accel','tcg',
      '-nodefaults','-display','none','-monitor','none','-no-reboot','-serial','file:'+str(cons),
      '-kernel',str(kernel),'-initrd',str(W/'boot.cpio.gz'),'-pidfile',str(W/'virt.pid'),
      '-append','console=ttyAMA0,115200 rdinit=/init panic=2 loglevel=7',
      '-netdev',f'user,id=lan,restrict=on,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-{guest}:80',
      '-device','virtio-net-device,netdev=lan,mac=52:54:00:16:22:01','-device','virtio-rng-device',
      '-chardev',f'file,id=report,path={obs}','-device','virtio-serial-device,id=vserial',
      '-device','virtserialport,chardev=report,name=lab.report,nr=1']
meta=dict(start=stamp(),host_port=port,guest=guest,argv=shlex.join(args),probes=[])
def save():
    (D/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def snapshots():
    data=contents(obs) or contents(cons)
    return data.split(b'=== SNAPSHOT END ===')[:-1]
def extract():
    for field in ['uptime','netstat','interfaces','processes','logs']:
        sep=field.encode()+b' ==='
        m=re.findall(rb'=== BEGIN '+sep+rb'\r?\n(.*?)=== END '+sep,contents(obs) or contents(cons),re.S)
        if m: (D/(field+'.txt')).write_bytes(m[-1])
def probe(name,path):
    cmd=['curl','-q','--noproxy','*','--http1.1','-siS','--raw','--connect-timeout','3','--max-time','16',
         '-H','Host: '+guest,'-H','Connection: close',f'http://127.0.0.1:{port}'+path]
    info={'stamp':stamp(),'command':shlex.join(cmd),'name':name}
    r=sp.run(cmd,capture_output=True)
    (D/(name+'.txt')).write_bytes(r.stdout)
    (D/(name+'.stderr')).write_bytes(r.stderr)
    info.update(exit=r.returncode,bytes=len(r.stdout),status=r.stdout.split(b'\r\n',1)[0][:96].decode('ascii','replace'))
    meta['probes'].append(info)
    print(info,flush=True)
    save()
    return r.stdout
def stop(sig,frame):
    raise SystemExit(128+sig)
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGHUP,stop)
duration=int(sys.argv[2])
with (D/'qemu.log').open('wb') as err:
    start=time.monotonic()
    p=sp.Popen(args,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    try:
        meta['pid']=p.pid
        save()
        print(stamp(),p.pid,port,flush=True)
        end_at=None
        while p.poll() is None and time.monotonic()-start<duration:
            c=contents(cons)
            if b'has been fired up in' in c and end_at is None:
                end_at=time.monotonic()
                meta['startup_banner']=stamp()
                save()
            if end_at and time.monotonic()-end_at>4 and snapshots(): break
            time.sleep(1)
        meta['pre_probe_s']=round(time.monotonic()-start,2)
        meta['banner_seen']=bool(end_at)
        extract()
        if p.poll() is None:
            ss=sp.run(['ss','-lntp',f'sport = :{port}'],capture_output=True)
            (D/'host-ss.txt').write_bytes(ss.stdout+ss.stderr)
            if ('pid='+str(p.pid)+',').encode() in ss.stdout:
                raw=probe('probes','/')
                if b'\r\nlocation: /admin/index.php\r\n' in raw.lower():
                    probe('index','/admin/index.php')
            else:
                meta['skipped']='port not confirmed to belong to this QEMU'
            count=len(snapshots())
            limit=time.monotonic()+23
            while p.poll() is None and len(snapshots())==count and time.monotonic()<limit:
                time.sleep(.5)
            extract()
    finally:
        if p.poll() is None:
            meta['shutdown']='SIGTERM from runner'
            p.terminate()
            try: p.wait(timeout=7)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
                meta['shutdown']='SIGKILL after TERM timeout'
        meta.update(end=stamp(),returncode=p.returncode,remaining=qemus(),snapshots=len(snapshots()))
        save()
        print(stamp(),'returncode',p.returncode, 'remaining',meta['remaining'],flush=True)
