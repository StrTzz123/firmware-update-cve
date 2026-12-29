#!/usr/bin/env python3
from pathlib import Path
import os,sys,time,json,signal,subprocess as sp,socket,shlex,datetime
root=Path(os.environ['RUN'])
os.chdir(root)
name=sys.argv[1]
o=root/'out'/name
o.mkdir(exist_ok=True)
k=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
ip='10.0.2.15' if name=='01-vendor' else '192.168.1.245'
net=ip.rsplit('.',1)[0]+'.0/24'
gport=80
url=f'http://127.0.0.1:{port}/'
q=['qemu-system-arm','-name','B06-04-'+name,'-no-user-config','-nodefaults','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-smp','1','-m','512M','-no-reboot','-display','none','-monitor','none','-pidfile',str(root/'_work/qemu.pid'),'-kernel',str(k),'-initrd',str(root/'_work/root.cpio'),'-append','console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/lab-init panic=-1 loglevel=7','-serial','file:'+str(o/'console.log'),'-netdev',f'user,id=n0,restrict=on,ipv6=off,net={net},hostfwd=tcp:127.0.0.1:{port}-{ip}:{gport}','-device','virtio-net-device,netdev=n0,mac=52:54:00:06:04:01','-device','virtio-serial-device','-chardev','file,id=obs,path='+str(o/'guest.log'),'-device','virtserialport,chardev=obs,name=lab.stats']
def now():return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def stop(*a):raise SystemExit(1)
for sign in [signal.SIGINT,signal.SIGTERM,signal.SIGHUP]:signal.signal(sign,stop)
def save():
    (o/'run.json').write_text(json.dumps(d,indent=2)+'\n')
d=dict(run=name,start=now(),host_port=port,guest=ip,guest_port=gport,requests=[])
(o/'qemu.cmd').write_text(shlex.join(q)+'\n')
with (o/'qemu.log').open('wb') as log, (o/'host-ss.txt').open('wb') as ss, (o/'probes.txt').open('wb') as probes:
    t=time.monotonic()
    p=sp.Popen(q,stdout=log,stderr=sp.STDOUT,stdin=sp.DEVNULL,start_new_session=True)
    try:
        d['pid']=p.pid
        save()
        for i,secs in enumerate(map(int,sys.argv[2:]),1):
            try:
                p.wait(timeout=max(0,secs-time.monotonic()+t))
                break
            except sp.TimeoutExpired: pass
            ss.write(f'=== {now()} ===\n'.encode()); ss.flush()
            sp.run(['ss','-lntp','sport','=',str(port)],stdout=ss,stderr=sp.STDOUT)
            cmd=['curl','-q','--noproxy','*','-sS','-i','--raw','--connect-timeout','2','--max-time','4','-H',f'Host: {ip}','-H','Connection: close',url]
            when=now()
            res=sp.run(cmd,capture_output=True,timeout=7)
            (o/f'get{i}.http').write_bytes(res.stdout)
            (o/f'get{i}.stderr').write_bytes(res.stderr)
            probes.write(f'=== {when} ===\n$ {shlex.join(cmd)}\n'.encode()+res.stdout+res.stderr+f'\n[curl exit={res.returncode}]\n'.encode()); probes.flush()
            d['requests'].append(dict(time=when,method='GET',path='/',exit=res.returncode,bytes=len(res.stdout),status=res.stdout.split(b'\n')[0][:100].decode('latin1').strip(),error=res.stderr.decode('latin1').strip()))
            save()
        time.sleep(2)
    finally:
        if p.poll() is None:
            d['stopped_by_runner']=True
            p.terminate()
            try:p.wait(timeout=5)
            except sp.TimeoutExpired:p.kill();p.wait()
        d.update(qemu_exit=p.returncode,end=now())
        save()
        print(json.dumps(d))
gl=(o/'guest.log').read_bytes() if (o/'guest.log').exists() else b''
if not gl and (o/'console.log').exists():gl=(o/'console.log').read_bytes()
with (o/'netstat.txt').open('wb') as f:
    for block in gl.split(b'--- netstat ---')[1:]:
        f.write(block.partition(b'--- proc ---')[0])
