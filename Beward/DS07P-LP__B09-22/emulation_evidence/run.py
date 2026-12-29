"""One ARM virt VM, localhost GET only. Keep serial and diagnostic streams separate."""
import os, sys, time, json, shlex, socket, signal, subprocess as sp
from datetime import datetime,timezone
from pathlib import Path
def stamp(): return datetime.now(timezone.utc).isoformat()
def interrupt(*args): raise KeyboardInterrupt
signal.signal(signal.SIGTERM,interrupt)
signal.signal(signal.SIGHUP,interrupt)
out=Path('out')/sys.argv[1]
out.mkdir(parents=True,exist_ok=True)
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
serial=out/'console.log'
diag=out/'netstat.txt'
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
name='B09-22-'+out.name
cmd=['qemu-system-arm','-name',name,'-M','virt,highmem=off','-cpu','cortex-a7','-smp','2','-m','512M','-accel','tcg',
     '-display','none','-nodefaults','-no-reboot','-monitor','none','-kernel',str(kernel),
     '-initrd','_work/guest.cpio','-append','console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=7 panic=-1',
     '-serial',f'file:{serial}','-chardev',f'file,id=log,path={diag}',
     '-device','virtio-serial-device','-device','virtserialport,nr=1,chardev=log,name=lab.diag','-device','virtio-rng-device',
     '-netdev',f'user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
     '-device','virtio-net-device,netdev=lan,mac=52:54:00:09:22:01','-pidfile','_work/vm.pid']
(out/'argv.txt').write_text(shlex.join(cmd)+'\n')
info=dict(start=stamp(),name=name,host_port=port,guest='10.0.2.15:80',attempts=[])
def record(): (out/'status.json').write_text(json.dumps(info,indent=2)+'\n')
with (out/'qemu.log').open('wb') as qlog,(out/'probes.txt').open('wb') as log:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=qlog,stderr=sp.STDOUT)
    try:
        info['pid']=vm.pid
        record()
        start=time.monotonic()
        next_try=0
        while vm.poll() is None:
            delta=time.monotonic()-start
            if delta>80 or (serial.exists() and serial.stat().st_size>16*1024*1024):
                info['limit']='80s or 16MiB serial'
                break
            data=serial.read_bytes() if serial.exists() else b''
            if b'[lab] probe window' in data and delta>=next_try and len(info['attempts'])<5:
                i=len(info['attempts'])+1
                url=f'http://127.0.0.1:{port}/'
                args=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','4','--http1.1','-i','-v','--raw','-H','Connection: close',url]
                a=dict(time=stamp(),cmd=shlex.join(args))
                res=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE)
                a.update(exit=res.returncode,stdout_bytes=len(res.stdout))
                log.write(res.stderr+res.stdout); log.flush()
                (out/f'get{i}.stdout').write_bytes(res.stdout)
                (out/f'get{i}.stderr').write_bytes(res.stderr)
                info['attempts'].append(a)
                record()
                next_try=delta+10
            time.sleep(.35)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(5)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        info.update(qemu_exit=vm.returncode,finish=stamp())
        record()
