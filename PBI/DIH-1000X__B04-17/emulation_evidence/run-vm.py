#!/usr/bin/env python3
from pathlib import Path
import socket, subprocess as sp, time, os, json, shlex, signal, sys, datetime, fcntl, contextlib
root=Path.cwd()
out=Path("out")
work=Path("_work")
lock=open(work/"vm.lock","w")
fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def trace(argv):
    with (out/'actual-commands.log').open('a') as log:
        print(stamp(),shlex.join([str(a) for a in argv]),file=log)
def run(argv,**kw):
    trace(argv)
    return sp.run(argv,**kw)
accel=sys.argv[1] if len(sys.argv)>1 else 'kvm'
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
console=out/'console.log'
cmd=['qemu-system-x86_64','-name','B04-17-6000V','-machine','pc','-accel',accel,'-cpu','host' if accel=='kvm' else 'max','-m','3072','-smp','2','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','stdio','-kernel',str(next((work/'kernel/boot').glob('vmlinuz-*'))),'-initrd',str(work/'guest.cpio'),'-append','console=ttyS0,115200 earlyprintk=serial,ttyS0,115200 rdinit=/init panic=2 loglevel=7 net.ifnames=0 random.trust_cpu=on','-netdev',f'user,id=lan,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80','-device','virtio-net-pci,netdev=lan,mac=52:54:00:04:17:01','-device','virtio-rng-pci']
info={'host_port':port,'host':'127.0.0.1','guest':'10.0.2.15:80','accel':accel,'start':stamp(),'probes':[]}
def record():
    (out/'vm.json').write_text(json.dumps(info,indent=2)+'\n')
def wait_for(marker,secs):
    until=time.monotonic()+secs
    while time.monotonic()<until:
        data=console.read_bytes()
        if marker in data: return True
        if proc.poll()!=None or b'Kernel panic' in data: break
        time.sleep(.4)
    return False
def capture(label,route):
    argv=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','4','--max-time','12','--raw','-sS','-i','-H','Connection: close',f'http://127.0.0.1:{port}'+route]
    r=run(argv,capture_output=True)
    (out/(label+'.http')).write_bytes(r.stdout)
    (out/(label+'.stderr')).write_bytes(r.stderr)
    first=r.stdout.split(b'\r\n',1)[0][:100].decode('latin-1')
    info['probes'].append(dict(timestamp=stamp(),path=route,file=label+'.http',rc=r.returncode,bytes=len(r.stdout),status=first))
    record()
    with (out/'probes.txt').open('ab') as f:
        f.write(('$ '+shlex.join(argv)+'\n').encode()+r.stdout+b'\n'+r.stderr+b'\n')
    print(route,r.returncode,first,len(r.stdout),flush=True)
trace(cmd)
t0=time.monotonic()
with console.open('wb') as serial,(out/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(cmd,stdin=sp.PIPE,stdout=serial,stderr=err)
    try:
        info['pid']=proc.pid
        record()
        print('started',proc.pid,port,stamp(),flush=True)
        ready=wait_for(b'=== LAB PROBE NOW ===',200 if accel=='kvm' else 370)
        info.update(serial_ready=ready,elapsed_to_snapshot_s=round(time.monotonic()-t0,2))
        if proc.poll() is None and (ready or b'=== LAB START' in console.read_bytes()):
            with (out/'ss-host.txt').open('wb') as ss:
                run(['ss','-lntp',f'sport = :{port}'],stdout=ss,stderr=sp.STDOUT)
            (out/'probes.txt').write_bytes(b'')
            capture('root','/')
            capture('welcome','/languageChange.do')
            capture('login','/jsp/user/login.jsp')
            capture('css','/css/base.css')
            time.sleep(15)
            capture('root-later','/')
            with contextlib.suppress(BrokenPipeError):
                proc.stdin.write(b'finish\n')
                proc.stdin.flush()
            try: proc.wait(timeout=25)
            except sp.TimeoutExpired: pass
        elif proc.poll() is None:
            time.sleep(3)
    finally:
        if proc.poll() is None:
            info['host_stop']='SIGTERM'
            proc.terminate()
            try: proc.wait(timeout=10)
            except sp.TimeoutExpired:
                info['host_stop']='SIGKILL'
                proc.kill()
                proc.wait()
        info.update(exit_code=proc.returncode,end=stamp(),duration_s=round(time.monotonic()-t0,2))
        log=console.read_bytes()
        info['poweroff_marker']=b'=== LAB POWER OFF ===' in log
        for key,filename in [('NET','netstat.txt'),('AFTER','netstat-after.txt'),('PS','processes.txt'),('CATALINA FINAL','catalina.log'),('ACCESS','access.log'),('APP','application.log')]:
            marker=('=== LAB '+key+' BEGIN ===').encode()
            end=('=== LAB '+key+' END ===').encode()
            if marker in log and end in log:
                (out/filename).write_bytes(log.split(marker,1)[1].split(b'\n',1)[1].split(end,1)[0])
        record()
        print('stopped',proc.pid,proc.returncode,stamp(),flush=True)
        with (out/'pgrep-vm-end.txt').open('wb') as f:
            run(['pgrep','-a','qemu-system'],stdout=f)
sys.exit(0 if info.get('serial_ready') and info.get('poweroff_marker') else 1)
