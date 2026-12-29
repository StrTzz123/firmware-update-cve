"""Serial capture + local HTTP check of one OpenWrt VM. Invoke after mkinit.py."""
import datetime, fcntl, json, os, re, shlex, signal, socket, subprocess, sys, time
from pathlib import Path
base=Path.home()/'lab_runs/B04-08'
work=base/'_work'
name=sys.argv[1]
duration=int(sys.argv[2])
assert re.fullmatch(r'[0-9]{2}-[a-z0-9-]+',name)
out=Path(os.environ.get('RUNOUT',str(base/'out')))/name
assert out.resolve().is_relative_to((base/'out').resolve())
lock=(work/'vm.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
out.mkdir()
kernel=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
console=out/'console.log'
obs=out/'observer.log'
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
cmd=['/usr/bin/qemu-system-mips','-M','malta','-cpu','24Kf','-m','256M','-smp','1','-accel','tcg','-nodefaults','-display','none','-monitor','none','-no-reboot',
     '-serial','file:'+str(console),'-serial','file:'+str(obs),
     '-kernel',str(kernel),'-initrd',str(work/'guest.cpio'),
     '-append','console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs loglevel=7 panic=0',
     '-nic',f'user,model=pcnet,restrict=on,ipv6=off,net=10.130.1.0/24,host=10.130.1.2,hostfwd=tcp:127.0.0.1:{port}-10.130.1.1:80',
     '-nic','user,model=pcnet,restrict=on,ipv6=off,net=10.0.3.0/24','-pidfile',str(work/'vm.pid')]
(out/'qemu.txt').write_text(shlex.join(cmd)+'\n')
def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stop(*args):
    raise SystemExit(128+args[0])
for sig in (signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,stop)
def capture(args,log):
    with (out/log).open('ab') as f:
        f.write(('\n'+stamp()+' $ '+shlex.join(args)+'\n').encode())
        f.flush()
        rc=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT).returncode
        f.write(f'\n[exit {rc}]\n'.encode())
        return rc
data=dict(start_utc=stamp(),host_port=port,guest='10.130.1.1:80',probes=[])
def probe(path):
    idx=len(data['probes'])+1
    raw=out/f'http-{idx}.raw'
    args=['/usr/bin/curl','-q','--noproxy','*','--http1.1','-i','-sS','--connect-timeout','2','--max-time','6','-H','Host: 10.130.1.1','-H','Connection: close',f'http://127.0.0.1:{port}'+path]
    with raw.open('wb') as f, (out/f'http-{idx}.stderr').open('wb') as err:
        t=stamp()
        rc=subprocess.run(args,stdout=f,stderr=err).returncode
    b=raw.read_bytes()
    error=(out/f'http-{idx}.stderr').read_bytes()
    with (out/'probes.txt').open('ab') as f:
        f.write((t+' $ '+shlex.join(args)+'\n').encode()+b+error+f'\n[exit {rc}]\n\n'.encode())
    status=(b.splitlines() or [b''])[0].decode('latin1')
    data['probes'].append(dict(utc=t,path=path,rc=rc,status=status,bytes=len(b)))
    return rc==0 and status.startswith('HTTP/')
def extract():
    if not obs.exists(): return
    b=obs.read_bytes()
    for tag,dest in [('netstat','netstat.txt'),('interfaces','interfaces.txt'),('status','status.txt'),('logread','logread.txt'),('guest-http','guest-http.txt')]:
        blocks=re.findall(rb'@@ '+tag.encode()+rb'\r?\n(.*?)@@ end-'+tag.encode()+rb'\r?\n',b,re.S)
        if blocks: (out/dest).write_bytes(blocks[-1])
with (out/'qemu.log').open('wb') as logfile:
    start=time.monotonic()
    proc=subprocess.Popen(cmd,stdout=logfile,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    try:
        data.update(pid=proc.pid)
        print(stamp(),'QEMU pid',proc.pid,'port',port,flush=True)
        checked=False
        while proc.poll() is None:
            time.sleep(1)
            elapsed=time.monotonic()-start
            c=console.read_bytes() if console.exists() else b''
            o=obs.read_bytes() if obs.exists() else b''
            if b'Kernel panic' in c:
                time.sleep(2); data['stop']='kernel panic'; break
            if (work/'stop').exists():
                (work/'stop').unlink(); data['stop']='manual'; break
            if not checked and (b':80 ' in o or elapsed>=duration-12):
                capture(['ss','-lntp','sport','=',str(port)],'host-ss.txt')
                checked=probe('/')
                if checked and data['probes'][-1]['status'].startswith('HTTP/1.1 200'):
                    if probe('/home.html') and name in ('03-full','04-runtime'):
                        subprocess.run(['bash',str(base/'out/landing.sh'),name],check=False)
                if not checked: checked=True
            if elapsed>=duration:
                data['stop']='time limit'
                if checked and proc.poll() is None and b':80 ' in o:
                    probe('/')
                break
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=8)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
        data.update(exitcode=proc.returncode,end_utc=stamp(),elapsed=round(time.monotonic()-start,2))
        (out/'run.json').write_text(json.dumps(data,indent=2)+'\n')
        extract()
        print(json.dumps(data),flush=True)
