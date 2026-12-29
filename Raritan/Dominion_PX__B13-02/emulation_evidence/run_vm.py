#!/usr/bin/env python3
"""One QEMU at a time. Collect the serial stream and optional loopback HTTP GETs."""
import datetime, fcntl, os, pathlib, re, shlex, signal, socket, subprocess, sys, time
from pathlib import Path
B = Path.home()/'lab_runs/B13-02'
os.chdir(B)
W = B/'_work'
lock=(W/'vm.lock').open('w')
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
mode, label, seconds = sys.argv[1:4]
assert mode in ('vendor','stock','virt') and re.fullmatch(r'[A-Za-z0-9_-]+', label)
base=Path(os.environ.get("O",B/'out')).resolve()
assert base==B/'out' or base.parent==B/'out'
out=base/label
out.mkdir(exist_ok=False)
cmd=['qemu-system-arm','-display','none','-monitor','none','-nodefaults','-no-reboot','-accel','tcg','-smp','1','-serial','stdio','-pidfile',str(W/'qemu.pid'),'-initrd',str(W/'ramfs.gz')]
ports={}
if mode=='vendor':
    cmd+=['-audio','none','-M','versatilepb','-cpu','arm926','-m','128M','-nic','none','-kernel',str(W/'rootfs/uImage'),'-append','console=ttyAMA0,115200 rdinit=/bin/init earlyprintk loglevel=8 panic=-1']
else:
    kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp' if mode=='stock' else W/'linux-6.6.166/arch/arm/boot/zImage'
    init='/bin/init' if mode=='stock' else '/lab/start'
    cmd+=['-M','virt,highmem=off','-cpu','cortex-a15','-m','512M','-kernel',str(kernel),'-append','console=ttyAMA0,115200 rdinit='+init+' loglevel=7 panic=-1 net.ifnames=0']
    if mode=='stock':
        cmd+=['-nic','none']
    else:
        net='user,id=local,restrict=on,net=192.168.77.0/24,host=192.168.77.2,dhcpstart=192.168.77.10'
        for guest in [80,443]:
            with socket.socket() as so:
                so.bind(('127.0.0.1',0))
                ports[guest]=so.getsockname()[1]
            net+=',hostfwd=tcp:127.0.0.1:%d-192.168.77.10:%d'%(ports[guest],guest)
        cmd+=['-netdev',net,'-device','virtio-net-device,netdev=local,mac=52:54:00:13:02:01','-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0']
def interrupted(n,frame):
    raise SystemExit(128+n)
for n in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):signal.signal(n,interrupted)
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def note(s):
    with (out/'run.log').open('a') as f: print(now(),s,file=f)
note(shlex.join(cmd))
start=time.monotonic()
with (out/'console.log').open('wb') as serial,(out/'qemu.stderr').open('wb') as err:
    p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=serial,stderr=err)
    try:
        note('pid='+str(p.pid))
        def check_http(roundno):
            with (out/'host-ss.txt').open('ab') as ss:
                filt='( sport = :%s or sport = :%s )'%(ports[80],ports[443])
                ss.write((now()+' ss -lntp '+filt+'\n').encode());ss.flush()
                subprocess.run(['ss','-lntp',filt],stdout=ss,stderr=subprocess.STDOUT)
            for g,port in ports.items():
                if p.poll() is not None:break
                url=('https' if g==443 else 'http')+'://127.0.0.1:%d/'%port
                curl=['curl','-q','--noproxy','*','--verbose','--silent','--show-error','--include','--http1.1','--connect-timeout','2','--max-time','4','--header','Host: 192.168.77.10','--header','Connection: close',url]
                note(shlex.join(curl))
                target=out/('curl-%02d-%s'%(roundno,g))
                with target.with_suffix('.raw').open('wb') as raw, target.with_suffix('.stderr').open('wb') as ef:
                    r=subprocess.run(curl,stdout=raw,stderr=ef)
                note('curl port=%d rc=%d stdout_bytes=%d'%(g,r.returncode,target.with_suffix('.raw').stat().st_size))
        rounds=[10,33,60,95] if ports else []
        while p.poll() is None and time.monotonic()-start<int(seconds):
            if rounds and time.monotonic()-start>=rounds[0]:
                check_http(rounds.pop(0))
            else:time.sleep(.25)
    finally:
        if p.poll() is None:
            note('observation deadline or interrupt, terminating own QEMU')
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill();p.wait()
        note('pid=%d exit=%s elapsed=%.2fs'%(p.pid,p.returncode,time.monotonic()-start))
s=(out/'console.log').read_bytes()
if ports:
    chunks=re.findall(rb'== lab: netstat ==.*?== lab: end netstat ==[^\n]*\n',s,flags=re.S)
    (out/'netstat.txt').write_bytes(b''.join(chunks))
    with (out/'probes.txt').open('wb') as f:
        for raw in sorted(out.glob('curl-*.raw')):
            for item in [raw,raw.with_suffix('.stderr')]:
                f.write(b'--- '+item.name.encode()+b' ---\n'+item.read_bytes()+b'\n')
print((out/'run.log').read_text(),(out/'qemu.stderr').read_text(errors='replace')[-800:],s[-1200:].decode(errors='replace'),sep='\n')
