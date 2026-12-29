#!/usr/bin/env python3
"""One foreground VM at a time. Save the raw serial streams and loopback GET results."""
import datetime, json, os, pathlib, re, shlex, socket, subprocess, sys, time, signal
from pathlib import Path
W=Path(os.environ["W"])
O=Path(os.environ["O"])
tag=sys.argv[1]
duration=int(sys.argv[2])
D=O/tag
D.mkdir(exist_ok=True)
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def log(*parts):
    print(now(),*parts,flush=True)
def reserve():
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    return s
s1,s2=reserve(),reserve()
ports=[s.getsockname()[1] for s in (s1,s2)]
kernel=W/'netboot/debian-installer/arm64/linux'
cmd=['qemu-system-aarch64','-name','B10-20-'+tag,'-machine','virt,gic-version=2','-cpu','cortex-a57','-m','768','-smp','1','-accel','tcg','-display','none','-no-user-config','-nodefaults','-monitor','none','-no-reboot',
     '-kernel',str(kernel),'-initrd',str(W/'run.cpio'),'-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/lab/start loglevel=7 panic=-1',
     '-serial','file:'+str(D/'console.log'),'-chardev','file,id=logger,path='+str(D/'observer.log'),
     '-device','virtio-serial-device,id=vser','-device','virtserialport,bus=vser.0,nr=1,chardev=logger,name=lab.log',
     '-object','rng-random,id=rng0,filename=/dev/urandom','-device','virtio-rng-device,rng=rng0',
     '-netdev',f'user,id=labnet,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,dhcpstart=192.168.1.15,hostfwd=tcp:127.0.0.1:{ports[0]}-192.168.1.1:80,hostfwd=tcp:127.0.0.1:{ports[1]}-192.168.1.1:443',
     '-device','virtio-net-device,netdev=labnet,mac=52:54:00:10:20:01']
log(shlex.join(cmd))
(D/'ports.json').write_text(json.dumps(dict(zip(['80','443'],ports)),indent=2)+'\n')
s1.close()
s2.close()
t0=time.monotonic()
def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,stop)
def capture(path):
    return path.read_bytes() if path.exists() else b''
def collect():
    for f in ('observer.log','console.log'):
        buf=capture(D/f)
        groups=re.findall(rb'=== NETSTAT ===\r?\n(.*?)=== END NETSTAT ===',buf,re.S)
        if groups:
            (D/'netstat.txt').write_bytes(groups[-1])
            return groups[-1]
    return b''
def probe(n):
    with open(D/'ss.txt','ab') as ss:
        args=['ss','-lntp','( sport = :%s or sport = :%s )'%tuple(ports)]
        log(shlex.join(args))
        subprocess.run(args,stdout=ss,stderr=subprocess.STDOUT)
    for scheme,port in zip(['http','https'],ports):
        if p.poll() is not None: return
        dest=D/(scheme+'-'+str(n))
        args=['curl','-q','--noproxy','*','-sS','--max-time','10','--connect-timeout','3','--http1.1','--raw','-i','-v','-H','Host: 192.168.1.1','-H','Connection: close']
        if scheme=='https': args+=['-k']
        args+=[f'{scheme}://127.0.0.1:{port}/']
        log(shlex.join(args))
        with open(str(dest)+'.raw','wb') as response, open(str(dest)+'.trace','wb') as trace:
            r=subprocess.run(args,stdout=response,stderr=trace)
        raw=Path(str(dest)+'.raw').read_bytes()
        log(scheme,n,'exit',r.returncode,'bytes',len(raw),'status',raw[:100].split(b'\r')[0])
        with open(D/'probes.txt','ab') as f:
            f.write((now()+' '+shlex.join(args)+'\n').encode())
            f.write(raw)
            f.write(('\n[curl exit '+str(r.returncode)+']\n').encode())
with open(D/'qemu.log','wb') as logfd:
    p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=logfd,stderr=subprocess.STDOUT)
    try:
        log('pid',p.pid)
        n=0
        while p.poll() is None:
            delta=time.monotonic()-t0
            stats=collect()
            if n==0 and b':80 ' in stats:
                n+=1
                probe(n)
            if delta>=duration or (W/'end-current').exists():
                if (W/'end-current').exists(): (W/'end-current').unlink()
                n+=1
                probe(n)
                break
            time.sleep(1)
    finally:
        if p.poll() is None:
            log('sending SIGTERM to owned pid',p.pid)
            p.terminate()
            try: p.wait(6)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        collect()
        log('QEMU exit',p.returncode,'elapsed',round(time.monotonic()-t0,1))
