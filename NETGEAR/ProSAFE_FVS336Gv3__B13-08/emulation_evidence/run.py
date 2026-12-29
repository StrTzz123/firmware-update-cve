#!/usr/bin/env python3
"""Launch only one bounded QEMU guest. Output is kept per attempt."""
import sys, subprocess as sp, os, time, socket, shlex, signal, json, re, datetime, pathlib, resource, fcntl
P=pathlib.Path
W=P('_work').resolve()
D=P(os.environ.get('REPORT','out'))/sys.argv[1]
cpu=sys.argv[2]
limit=int(sys.argv[3])
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
lock=(W/'vm.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
D.mkdir(exist_ok=False)
def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]: signal.signal(sig,stop)
def command(args,log,**kwargs):
    with (D/log).open("ab") as f:
        f.write(('\n'+stamp()+' $ '+shlex.join(args)+'\n').encode())
        f.flush()
        r=sp.run(args,stdout=f,stderr=sp.STDOUT,stdin=sp.DEVNULL,**kwargs)
        f.write(('\nexit='+str(r.returncode)+'\n').encode())
    return r.returncode
socks=[socket.socket() for i in range(2)]
for s in socks: s.bind(('127.0.0.1',0))
ports={p:s.getsockname()[1] for p,s in zip((80,443),socks)}
def check(n):
    command(['ss','-lntp','( sport = :%d or sport = :%d )'%(ports[80],ports[443])],'host-ss.txt')
    for guest,host in ports.items():
        scheme="https" if guest==443 else "http"
        args=['curl','-q','--noproxy','*','-i','--raw','--http1.1','--max-time','5','--connect-timeout','3','-sS','-H','Host: 192.168.0.1','-H','Connection: close']
        if guest==443: args+=['-k']
        args+=['%s://127.0.0.1:%d/'%(scheme,host)]
        name='%02d-%s'%(n,scheme)
        with (D/(name+'.raw')).open('wb') as f, (D/(name+'.stderr')).open('wb') as e:
            t=stamp()
            r=sp.run(args,stdin=sp.DEVNULL,stdout=f,stderr=e)
        with (D/'probes.txt').open('ab') as log:
            log.write(('\n'+t+' $ '+shlex.join(args)+'\n').encode())
            for suff in ['.raw','.stderr']: log.write((D/(name+suff)).read_bytes())
            log.write(('\nexit='+str(r.returncode)+'\n').encode())
fwd=','.join('hostfwd=tcp:127.0.0.1:%d-10.0.2.15:%d'%(h,g) for g,h in ports.items())
qemu=[str(W/'qbuild/qemu-system-mips64'),'-L','/usr/share/qemu'] if '--extended' in sys.argv else ['qemu-system-mips64']
args=qemu+['-M','malta','-cpu',cpu,'-m','256','-smp','1','-accel','tcg','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','stdio','-kernel',str(next((W/'boot').glob('vmlinux-*'))),'-initrd',str(W/'guest.cpio'),'-append','console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs panic=0 loglevel=7','-nic','user,model=pcnet,restrict=on,net=10.0.2.0/24,'+fwd,'-nic','user,model=pcnet,restrict=on,net=10.0.3.0/24','-pidfile',str(W/'vm.pid')]
if '--guest-get' in sys.argv: args+=['-serial','file:'+str((D/'guest-serial.log').resolve())]
if '--trace' in sys.argv: args+=['-d','int','-D',str(W/'interrupts.log')]
(D/'argv.txt').write_text(shlex.join(args)+'\n')
info={'utc_start':stamp(),'ports_guest_to_loopback':ports,'limit_s':limit,'checkpoints':0}
def save():
    (D/'run.json').write_text(json.dumps(info,indent=2)+'\n')
for s in socks: s.close()
start=time.monotonic()
console=D/'console.log'
with console.open('wb') as f, (D/'qemu.stderr').open('wb') as e:
    proc=sp.Popen(args,stdout=f,stderr=e,stdin=sp.DEVNULL)
    try:
        info['pid']=proc.pid
        save()
        while proc.poll() is None:
            data=console.read_bytes()
            if b'Kernel panic' in data or b'[lab] done' in data or len(data)>8000000:
                info['stop']='panic' if b'Kernel panic' in data else 'done' if b'[lab] done' in data else 'log limit'
                time.sleep(1)
                break
            if time.monotonic()-start>limit:
                info['stop']='time limit'
                break
            if data.count(b'[lab] probe')>info['checkpoints']:
                info['checkpoints']+=1
                save()
                check(info['checkpoints'])
                if '--more-clients' in sys.argv and info['checkpoints']==3:
                    sp.run(['bash','out/extra-clients.sh',str(D),str(ports[443])],check=True)
            time.sleep(.3)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except sp.TimeoutExpired: proc.kill();proc.wait()
        info.update(utc_end=stamp(),exit_status=proc.returncode,elapsed_s=round(time.monotonic()-start,2))
        save()
        command(['ss','-lntp','( sport = :%d or sport = :%d )'%(ports[80],ports[443])],'after-ss.txt')
        (D/'netstat.txt').write_bytes(b''.join(re.findall(rb'\[lab\] netstat begin.*?\[lab\] netstat end\r?\n',console.read_bytes(),re.S)))
        print(info)
