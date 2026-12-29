#!/usr/bin/env python3
"""Run one QEMU guest at a time. Execute from the firmware directory."""
import os,sys,time,signal,subprocess as sp,fcntl,re,json,shlex,socket,datetime
from pathlib import Path
base=Path.cwd()
work=base/'_work'
assert base==Path.home()/'lab_runs/B08-25'
lock=(work/'lock').open('a+')
fcntl.flock(lock, fcntl.LOCK_EX)
mode,run=sys.argv[1:3]
assert mode in ('install','disk','serial') and re.fullmatch('[a-z0-9-]+',run)
dest=base/'out'/run
dest.mkdir()
disk=work/'panabit.raw'
pidfile=work/'qemu.pid'
if pidfile.exists():
    raise SystemExit('Check existing QEMU PID before proceeding')
def log(*a):
    line=' '.join([datetime.datetime.now(datetime.timezone.utc).isoformat(),*map(str,a)])
    with (dest/'events.log').open('a') as f: print(line,file=f)
    print(line,flush=True)
if mode=='install':
    with disk.open('xb') as f: f.truncate(8*1024**3)
else:
    assert disk.is_file()
name='B08-25-compat'
args=['qemu-system-x86_64','-name',name,'-machine','q35','-accel','kvm','-cpu','host',
    '-smp','4,sockets=1,cores=4,threads=1','-m','4096M','-nodefaults','-display','none',
    '-vga','std','-no-reboot','-monitor','none','-pidfile',str(pidfile),
    '-serial','stdio','-serial','file:'+str(dest/'ttyS1.log'),'-serial','file:'+str(dest/'ttyS2.log'),
    '-drive',f'file={disk},if=none,id=os,format=raw',
    '-device','ide-hd,drive=os,bus=ide.0,bootindex=1,serial=B0825VIRTUAL',
    '-device','virtio-rng-pci']
if mode=='install':
    args+=['-kernel','_work/iso/kernel/vmlinuz-5.4.119','-initrd','_work/observed.img',
       '-append','waitusb=10 udev.children-max=1 rd.udev.children-max=1 net.ifnames=0 console=tty0 console=ttyS0,9600n8 loglevel=7 panic=-1']
if mode=='serial':
    args+=['-kernel','_work/rootfs/boot/vmlinuz-5.4.119','-initrd','_work/rootfs/boot/initrd.img-5.4.119',
       '-append',(work/'cmdline').read_text().strip()+' console=tty0 console=ttyS0,9600n8 loglevel=7 panic=-1']
mgmt='user,id=mgmt,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.1,dhcpstart=192.168.0.200'
if mode!='install':
    for p in [80,443]: mgmt+=f',hostfwd=tcp:127.0.0.1:0-192.168.0.200:{p}'
nic=sys.argv[3] if len(sys.argv)>3 else 'e1000'
assert nic in ('igb','e1000','e1000e','virtio-net-pci')
args+=['-netdev',mgmt,'-device',f'{nic},netdev=mgmt,mac=52:54:00:08:25:01,addr=03.0',
       '-netdev','hubport,id=data0,hubid=25','-device','igb,netdev=data0,mac=52:54:00:08:25:02,addr=04.0',
       '-qmp','unix:_work/qmp.sock,server=on,wait=off']
(dest/'qemu.cmd').write_text(shlex.join(args)+'\n')
console=dest/'console.log'
def stop(signum,frame): raise SystemExit(f'signal {signum}')
for n in (signal.SIGTERM,signal.SIGHUP):signal.signal(n,stop)
t0=time.monotonic()
with console.open('wb') as out,(dest/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(args,stdin=sp.PIPE,stdout=out,stderr=err)
    try:
        log('QEMU started',proc.pid,mode)
        offset=0
        steps=[
         ('This installation will delete',b'\t\r'),
         ('Which disk',b'\r'),
         ('We will format disk',b'\t\r'),
         ('Which NIC',b'\r'),
         ('MGT PORT:',b'\r'),
        ] if mode=='install' else []
        def send(data):
            log('ttyS0 input',repr(data))
            proc.stdin.write(data)
            proc.stdin.flush()
        while proc.poll() is None and time.monotonic()-t0<240:
            time.sleep(.25)
            if (dest/'stop').exists():break
            if (work/'keys').exists():
                data=(work/'keys').read_bytes()
                (work/'keys').unlink()
                send(data)
            if steps:
                raw=console.read_bytes()[offset:]
                plain=re.sub(rb'\x1b\[[0-9;?]*[ -/]*[@-~]',b'',raw)
                if steps[0][0].encode() in plain:
                    label,keys=steps.pop(0)
                    log('Installer prompt:',label)
                    time.sleep(.7)
                    offset=console.stat().st_size
                    send(keys)
        if proc.poll() is None:
            log('Stop requested' if (dest/'stop').exists() else 'time limit')
        else: log('QEMU exited',proc.returncode)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=12)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        log('reaped',proc.pid,'exit',proc.returncode)
        if pidfile.is_file() and pidfile.read_text().strip()==str(proc.pid):pidfile.unlink()
        (work/'qmp.sock').unlink(missing_ok=True)
sys.exit(proc.returncode)

