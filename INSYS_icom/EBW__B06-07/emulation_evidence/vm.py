#!/usr/bin/env python3
"""One transient, isolated ARM guest. All output is local to the run directory."""
import json,os,shlex,signal,socket,subprocess,sys,time
from pathlib import Path
base=Path(os.environ['BASE'])
work=base/'_work'
out=Path(os.environ['OUT'])
dest=out/sys.argv[1]
dest.mkdir(exist_ok=True)
serial=dest/'console.log'
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
ports=[port(),port()]
while ports[0]==ports[1]: ports[1]=port()
ip='192.168.1.1'
network='user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2'
for hp,gp in zip(ports,(80,443)):
    network+=f',hostfwd=tcp:127.0.0.1:{hp}-{ip}:{gp}'
parts=','.join(['256k']*13+['4m(kernel)','4m(data)','2m(config)','1m(oem)','-(local)'])
args='console=ttyAMA0,115200 rdinit=/lab/init panic=2 loglevel=7 mtdram.total_size=16384 "mtdparts=mtdram test device:'+parts+'"'
cmd=['qemu-system-arm','-name','B06-07-ebw','-no-user-config','-nodefaults','-display','none',
     '-monitor','none','-serial','file:'+str(serial),'-no-reboot','-M','virt','-cpu','cortex-a15',
     '-accel','tcg','-m','256M','-smp','1','-kernel',str(out/'zImage-6.1.100-oabi'),
     '-initrd',str(work/'lab.cpio'),'-append',args,'-pidfile',str(work/'lab.pid'),
     '-netdev',network,'-device','virtio-net-device,netdev=n0,mac=52:54:00:06:07:01',
     '-object','rng-random,id=rng0,filename=/dev/urandom','-device','virtio-rng-device,rng=rng0']
if os.getenv("DUAL_NIC")=="1":
    # virt's MMIO buses enumerate in the reverse order of device creation.
    peer=['-netdev','hubport,id=n1,hubid=4','-device','virtio-net-device,netdev=n1,mac=52:54:00:06:07:02']
    where=cmd.index('-netdev')
    cmd[where:where]=peer
(dest/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
meta={'host_port':ports[0],'https_host_port':ports[1],'guest':ip,'started':time.strftime('%FT%T%z')}
def stop(sig,frame): raise SystemExit(128+sig)
for sig in [signal.SIGINT,signal.SIGTERM,signal.SIGHUP]: signal.signal(sig,stop)
def save():
    (dest/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def probe(scheme,hp,stem):
    request=['curl','-q','--noproxy','*','--verbose','--http1.1','--include','--raw','--max-time','5',
             '-H','Host: '+ip,'-H','Connection: close']
    if scheme=='https': request.append('--insecure')
    request.append(f'{scheme}://127.0.0.1:{hp}/')
    with (dest/(stem+'.txt')).open('wb') as stdout,(dest/(stem+'.verbose')).open('wb') as stderr:
        result=subprocess.run(request,stderr=stderr,stdout=stdout,stdin=subprocess.DEVNULL)
    meta[stem]={'cmd':shlex.join(request),'rc':result.returncode,'bytes':Path(stdout.name).stat().st_size,'time':time.strftime('%FT%T%z')}
    save()
with (dest/'qemu.log').open('wb') as log:
    vm=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    try:
        meta['pid']=vm.pid
        save()
        start=time.monotonic()
        for when,stem in ((14,'early'),(29,'probes')):
            while vm.poll() is None and time.monotonic()-start<when: time.sleep(.25)
            if vm.poll() is not None: break
            with (dest/'host-ss.txt').open('ab') as f:
                subprocess.run(['ss','-ltnp',f'( sport = :{ports[0]} or sport = :{ports[1]} )'],stdout=f,stderr=f)
            probe('http',ports[0],stem)
            if stem=='probes': probe('https',ports[1],'https')
        while vm.poll() is None and time.monotonic()-start<44: time.sleep(.25)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(5)
            except subprocess.TimeoutExpired: vm.kill(); vm.wait()
        meta.update(qemu_rc=vm.returncode,ended=time.strftime('%FT%T%z'))
        save()
if serial.exists():
    b=serial.read_bytes()
    blocks=b.split(b'[LAB] netstat')[1:]
    (dest/'netstat.txt').write_bytes(b''.join(s.split(b'[LAB] end')[0] for s in blocks if b'[LAB] end' in s))

