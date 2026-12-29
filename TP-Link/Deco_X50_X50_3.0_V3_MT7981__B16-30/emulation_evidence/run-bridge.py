#!/usr/bin/env python3
"""Run a single isolated, time-limited full system guest and save its serial/HTTP output."""
import datetime, fcntl, json, os, shlex, signal, socket, subprocess, sys, time
from pathlib import Path
w, o = (Path(os.environ[v]) for v in ('W','O'))
name=sys.argv[1]
limit=int(sys.argv[2])
dest=o/name
dest.mkdir(exist_ok=False)
guard=(w/'vm.lock').open('w')
fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
vendor=name=='vendor'
console=dest/'console.log'
observer=dest/'observer.log'
def freeport():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
ports={80:freeport(),443:freeport()} if not vendor else {}
while len(set(ports.values()))!=len(ports):
    ports[443]=freeport()
net='user,id=nic,restrict=on,ipv6=off'+''.join(f',hostfwd=tcp:127.0.0.1:{h}-10.0.2.15:{g}' for g,h in ports.items())
args=['qemu-system-aarch64','-machine','virt,gic-version=2','-cpu','cortex-a53','-m','768M','-smp','2','-accel','tcg,thread=multi',
      '-kernel',str(w/('Image-vendor' if vendor else 'Image-virt')),'-initrd',str(w/'initrd.gz'),
      '-append','console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/init loglevel=7 panic=0',
      '-display','none','-monitor','none','-no-reboot','-serial',f'file:{console}','-serial',f'file:{observer}',
      '-netdev',net,'-device','virtio-net-pci,netdev=nic','-device','virtio-rng-pci']
lanports={}
for po in [80,443]:
    while True:
        port=freeport()
        if port not in [*lanports.values(),*ports.values()]: break
    lanports[po]=port
for i in (1,2,3,4):
    user=f'user,id=lan{i},restrict=on,ipv6=off'
    if i==4:
        user+=',net=192.168.68.0/22,host=192.168.68.2,dns=192.168.68.3,dhcpstart=192.168.68.50'
        user+=''.join(f',hostfwd=tcp:127.0.0.1:{h}-192.168.68.1:{g}' for g,h in lanports.items())
    else:
        user+=f',net=10.0.{10+i}.0/24'
    args+=['-netdev',user,'-device',f'virtio-net-pci,netdev=lan{i},mac=52:54:00:12:35:0{i}']
def iso():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):
    signal.signal(sig,stop)
def note(*a):
    print(iso(),*a,flush=True)
    with (dest/'run.log').open('a') as f: print(iso(),*a,file=f)
def get(scheme,path,label):
    port=(lanports if label.startswith('lan-') else ports)[80 if scheme=='http' else 443]
    cmd=['curl','-q','-i','--raw','-sS','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','7','-H','Host: tplinkdeco.net','-H','Connection: close']
    if scheme=='https': cmd+=['-k']
    cmd+=[f'{scheme}://127.0.0.1:{port}{path}']
    note(label,shlex.join(cmd))
    with (dest/(label+'.txt')).open('wb') as f, (dest/(label+'.stderr')).open('wb') as err:
        res=subprocess.run(cmd,stdout=f,stderr=err)
    note(label,'curl rc',res.returncode,(dest/(label+'.txt')).read_bytes()[:90])
    return res.returncode==0
note('run',name, 'max seconds',limit, 'guest->host',ports, shlex.join(args))
result={'name':name,'start':iso(),'ports_guest_to_loopback':ports,'lan_guest_to_loopback':lanports,'command':args}
t0=time.monotonic()
with (dest/'qemu.log').open('wb') as err:
    p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=err,stderr=subprocess.STDOUT)
    note('pid',p.pid)
    try:
        (dest/'pid.txt').write_text(str(p.pid)+'\n')
        done=False
        late=False
        while p.poll() is None:
            elapsed=time.monotonic()-t0
            if (w/('finish-'+name)).exists() or elapsed>=limit:break
            if not vendor and elapsed>5 and observer.exists() and (not done or (not late and elapsed>limit-24)):
                data=observer.read_bytes()
                if not data and console.exists(): data=console.read_bytes()
                if (b'/uhttpd' in data and b'LISTEN' in data and b':80 ' in data and b':443 ' in data) or elapsed>limit-18:
                    prefix='late-' if done else ''
                    if done: late=True
                    done=True
                    got=get('http','/',prefix+'http-root')
                    if got: get('http','/webpages/index.html',prefix+'http-index')
                    if b':443 ' in data:
                        if get('https','/',prefix+'https-root'):get('https','/webpages/index.html',prefix+'https-index')
                    if late:
                        for scheme in ['http','https']:
                            if get(scheme,'/','lan-'+scheme+'-root'):
                                get(scheme,'/webpages/index.html','lan-'+scheme+'-index')
            time.sleep(.5)
    finally:
        was_running=p.poll() is None
        if was_running:
            p.terminate()
            try:p.wait(timeout=6)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        result.update(pid=p.pid,exit_code=p.returncode,terminated_by_runner=was_running,elapsed_s=round(time.monotonic()-t0,2),end=iso())
        (dest/'run.json').write_text(json.dumps(result,indent=2)+'\n')
        note('end',p.returncode, 'elapsed',result['elapsed_s'],'terminated by runner',was_running)
