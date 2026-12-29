import sys,os,time,socket,shlex,subprocess as sp,signal,json
from pathlib import Path
stage, limit = sys.argv[1], int(sys.argv[2])
base=Path.cwd()
out=base/'out'/stage
out.mkdir(exist_ok=True)
work=base/'_work'
name='B09-19-compat'
def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]
hp=port()
cmd=['qemu-system-aarch64','-name',name,'-M','virt','-cpu','cortex-a53','-accel','tcg','-m','768M','-smp','2','-display','none','-monitor','none','-nodefaults','-no-reboot',
     '-kernel',str(work/'debian/linux'),'-initrd',str(work/'guest.cpio'),
     '-append','console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs net.ifnames=0 panic=-1 loglevel=7',
     '-serial','file:'+str(out/'console.log'),
     '-chardev','file,id=diag,path='+str(out/'guest.log'),
     '-device','virtio-serial-device','-device','virtserialport,chardev=diag,name=lab.diag',
     '-device','virtio-rng-device',
     '-netdev',f'user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:{hp}-10.0.2.15:80',
     '-device','virtio-net-device,netdev=lan,mac=52:54:00:09:19:01',
     '-pidfile',str(work/'vm.pid')]
if stage=='pass5' or stage=='wired':
    idx=cmd.index('-netdev')
    cmd[idx:idx]=['-netdev','hubport,id=other,hubid=19','-device','virtio-net-device,netdev=other,mac=52:54:00:09:19:02']
def stop(*args):
    raise SystemExit(128+args[0])
for sg in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(sg,stop)
(out/'cmd.txt').write_text(shlex.join(cmd)+'\n')
(out/'host_port').write_text(str(hp)+'\n')
with (out/'qemu.log').open('wb') as err, (out/'run.log').open('w',buffering=1) as log:
    def note(*args): print(time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),*args,file=log)
    vm=sp.Popen(cmd,stdout=err,stderr=err,stdin=sp.DEVNULL)
    try:
        note('start',name,'pid',vm.pid,'port',hp)
        start=time.monotonic()
        while time.monotonic()-start < limit and vm.poll() is None:
            if (work/'stop').exists(): break
            time.sleep(1)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(8)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        note('reaped',vm.pid,'exit',vm.wait())
