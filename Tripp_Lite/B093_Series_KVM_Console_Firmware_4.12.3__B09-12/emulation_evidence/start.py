import json,os,pathlib,signal,socket,subprocess,sys,time,shlex
P=pathlib.Path
w=P(os.environ['W'])
o=P(os.environ['O'])
kernel=P.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
ports={str(p):port() for p in [80,443]}
net='user,id=lan,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart=192.168.76.10'
for g,h in ports.items():
    net+=f',hostfwd=tcp:127.0.0.1:{h}-192.168.76.10:{g}'
cmd=['qemu-system-arm','-name','B09-12-lab','-M','virt,highmem=off','-cpu','cortex-a15',
     '-m','768M','-smp','2','-accel','tcg','-display','none','-monitor','none','-nodefaults','-no-reboot',
     '-kernel',str(kernel),'-initrd',str(w/'boot.cpio'),'-append','console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs net.ifnames=0 panic=-1 loglevel=7',
     '-serial',f'file:{o}/console.log','-chardev',f'file,id=diag,path={o}/guest.log','-device','virtio-serial-device',
     '-device','virtserialport,chardev=diag,name=lab.diag','-device','virtio-rng-device',
     '-netdev','hubport,id=other,hubid=1','-device','virtio-net-device,netdev=other,mac=52:54:00:09:12:02',
     '-netdev',net,'-device','virtio-net-device,netdev=lan,mac=52:54:00:09:12:01','-pidfile',str(w/'qemu.pid')]
(o/'qemu-command.txt').write_text(shlex.join(cmd)+'\n')
(o/'ports.json').write_text(json.dumps(ports,indent=2)+'\n')
def term(*_):
    raise SystemExit(143)
for s in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
    signal.signal(s,term)
t=time.monotonic()
with (o/'qemu.log').open('wb') as log:
    vm=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
    try:
        print(time.strftime('%FT%T%z'),'VM',vm.pid,ports,flush=True)
        while vm.poll() is None and time.monotonic()-t < int(os.getenv("VM_TIMEOUT","300")) and not (w/'stop').exists():
            time.sleep(1)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(10)
            except subprocess.TimeoutExpired:
                vm.kill(); vm.wait()
        print(time.strftime('%FT%T%z'),'exit',vm.returncode,'seconds',round(time.monotonic()-t,1),flush=True)
