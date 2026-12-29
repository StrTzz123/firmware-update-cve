#!/usr/bin/env python3
import os, sys, socket, subprocess as sp, shlex, time, signal, json, fcntl, datetime as dt
from pathlib import Path
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
tag=sys.argv[1]
duration=int(sys.argv[2])
work=Path('_work').resolve()
out=Path('out',tag)
out.mkdir(exist_ok=True)
lock=open(work/'qemu.lock','w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def reserve():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
ports={}
for p in [80,443]:
    h=reserve()
    while h in ports.values(): h=reserve()
    ports[p]=h
ip=os.getenv('GUEST','192.168.1.108')
net=ip.rsplit('.',1)[0]
nic=f'user,id=lan,restrict=on,net={net}.0/24,host={net}.2,dhcpstart={ip}'
for p,h in ports.items(): nic+=f',hostfwd=tcp:127.0.0.1:{h}-{ip}:{p}'
accel=os.getenv('ACCEL','kvm')
initrd=os.getenv('INITRD','rootfs.gz')
args=['qemu-system-x86_64','-name','B02-26-'+tag,'-machine','q35','-cpu','host' if accel=='kvm' else 'max','-accel',accel,'-smp','4','-m','3072','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','file:'+str(out/'console.log'),'-serial','file:'+str(out/'diagnostics.log'),'-pidfile',str(work/'vm.pid'),'-kernel',str(work/'bzImage'),'-initrd',str(work/initrd),'-append','console=ttyS0,115200 earlyprintk=serial,ttyS0,115200 root=/dev/ram0 rw ramdisk_size=327680 loglevel=7 panic=-1 '+os.getenv('EXTRA',''),'-drive','file='+str(work/'dom.raw')+',format=raw,if=none,id=dom,snapshot=on','-device','ide-hd,drive=dom,bus=ide.0','-netdev',nic,'-device','igb,netdev=lan,mac=52:54:00:02:26:01','-netdev','user,id=lan2,restrict=on,net=192.168.2.0/24','-device','igb,netdev=lan2,mac=52:54:00:02:26:02']
if tag!='baseline':
    args[args.index('igb,netdev=lan,mac=52:54:00:02:26:01')]+=',addr=03.0,multifunction=on'
    args[-1]+=',addr=03.1'
if tag not in ['baseline','stock']:
    args[args.index('-netdev'):args.index('-netdev')]=['-device','pcie-root-port,id=rp1,chassis=1,slot=3,addr=03.0']
    args=[a.replace('addr=03.', 'bus=rp1,addr=00.') if a.startswith('igb,') else a for a in args]
if tag not in ['baseline','stock','pcie']:
    args[args.index('-netdev'):args.index('-netdev')]=['-device','pcie-root-port,id=rp2,chassis=2,slot=4,addr=04.0']
    args[-1]=args[-1].replace('bus=rp1,addr=00.1','bus=rp2,addr=00.0')
if tag in ('display','graphics','fallback','efi','control'):
    args+=['-device','VGA,addr=02.0','-audiodev','none,id=silent','-device','intel-hda,addr=1b.0','-device','hda-duplex,audiodev=silent']
if tag in ('efi','control'):
    args=[a.replace('/dom.raw,','/dom_video.raw,') for a in args]
if tag in ('efi','control'):
    args+=['-bios','/usr/share/ovmf/OVMF.fd']
(out/'qemu.cmd').write_text(shlex.join(args)+'\n')
print(now(),tag,ports,ip,flush=True)
def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]:signal.signal(sig,stop)
def probe():
    with (out/'probes.txt').open('ab',buffering=0) as f:
        for p,h in ports.items():
            url=('https' if p==443 else 'http')+f'://127.0.0.1:{h}/'
            cmd=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','5','-iksSv','--http1.1','-H',f'Host: {ip}','-H','Connection: close',url]
            f.write((now()+' $ '+shlex.join(cmd)+'\n').encode())
            cp=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE)
            (out/f'{p}.response').write_bytes(cp.stdout)
            (out/f'{p}.trace').write_bytes(cp.stderr)
            f.write(cp.stderr+cp.stdout+f'\n[curl exit={cp.returncode} stdout={len(cp.stdout)} bytes]\n'.encode())
            print(now(),url,cp.returncode,len(cp.stdout),flush=True)
with (out/'qemu.log').open('wb') as log:
    process=sp.Popen(args,stdout=log,stderr=sp.STDOUT,stdin=sp.DEVNULL)
    start=time.monotonic()
    info=dict(start=now(),pid=process.pid,tag=tag,guest=ip,ports=ports,seconds=duration)
    (out/'vm.json').write_text(json.dumps(info,indent=2)+'\n')
    try:
        for sec in range(duration):
            if process.poll()!=None: break
            if sec==3:
                ss=sp.check_output(['ss','-lntp'],text=True)
                (out/'host-ss.txt').write_text('\n'.join(l for l in ss.splitlines() if f'pid={process.pid},' in l)+'\n')
            if tag not in ('baseline','stock','pcie') and sec in {min(20,duration//2),duration-12} and (out/'host-ss.txt').exists():
                if all(('127.0.0.1:'+str(h)) in (out/'host-ss.txt').read_text() for h in ports.values()): probe()
            if (work/'stop').exists(): break
            time.sleep(max(0,start+sec+1-time.monotonic()))
    finally:
        for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]:signal.signal(sig,signal.SIG_IGN)
        info['stopped_by_runner']=process.poll()==None
        if process.poll()==None: process.terminate()
        try: process.wait(timeout=8)
        except sp.TimeoutExpired:
            process.kill()
            process.wait()
        info.update(end=now(),exit=process.returncode)
        (out/'vm.json').write_text(json.dumps(info,indent=2)+'\n')
        print(now(),info,flush=True)
        (work/'stop').unlink(missing_ok=True)

