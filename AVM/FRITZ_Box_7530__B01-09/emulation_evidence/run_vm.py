#!/usr/bin/env python3
"""Run one foreground ARM guest with an isolated user-mode network and capture serial + loopback HTTP."""
import os, pathlib, time, subprocess as sp, socket, sys, shlex, signal, shutil, re, gzip, stat
P = pathlib.Path
W, O, K = [P(os.environ[k]) for k in ("W","O","K")]
mode, seconds = sys.argv[1], float(sys.argv[2])
assert re.fullmatch('[a-z0-9_-]+',mode)
d = O/mode
d.mkdir(exist_ok=True)
kernel=K/'vmlinuz-6.1.0-50-armmp'
image=W/'initramfs.gz'
def archive(f):
    ino=0
    def entry(name, perms, data=b'', major=0, minor=0):
        nonlocal ino
        ino+=1
        key=name.encode()+b'\x00'
        vals=(ino,perms,0,0,1,0,len(data),0,0,major,minor,len(key),0)
        header=b'070701'+(''.join('%08x'%v for v in vals)).encode()+key
        f.write(header+b'\0'*(-len(header)%4)+data+b'\0'*(-len(data)%4))
    entry('dev/console',stat.S_IFCHR|0o600,b'',5,1)
    entry('dev/null',stat.S_IFCHR|0o666,b'',1,3)
    entry('lab',stat.S_IFDIR|0o755)
    entry('lab/mode',stat.S_IFREG|0o644,(mode+'\n').encode())
    entry('lab/init',stat.S_IFREG|0o755,(O/'guest-init.sh').read_bytes())
    if mode!='stock': entry('lab/'+mode,stat.S_IFREG|0o755,(O/(mode+'.sh')).read_bytes())
    for name in ('virtio_mmio','failover','net_failover','virtio_net','virtio-rng'):
        entry('lab/'+name+'.ko',stat.S_IFREG|0o644,(K/'modules'/(name+'.ko')).read_bytes())
    entry('TRAILER!!!',0)
with image.open('wb') as buf:
    with (W/'base.gz').open('rb') as base: shutil.copyfileobj(base,buf)
    with gzip.GzipFile(fileobj=buf,mode='wb',mtime=0) as g: archive(g)
socks=[socket.socket() for _ in range(2)]
for s in socks: s.bind(('127.0.0.1',0))
p,q=[s.getsockname()[1] for s in socks]
net='user,id=n0,restrict=on,net=192.168.178.0/24,host=192.168.178.2,dhcpstart=192.168.178.15'
net+=f',hostfwd=tcp:127.0.0.1:{p}-192.168.178.1:80,hostfwd=tcp:127.0.0.1:{q}-192.168.178.1:443'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','512M','-smp','1','-accel','tcg,thread=single','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','stdio','-kernel',str(kernel),'-initrd',str(image),'-append','console=ttyAMA0,115200 rdinit=/lab/init loglevel=7 panic=-1 net.ifnames=0','-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:01:09:01','-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0','-pidfile',str(W/'qemu.pid')]
(d/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
def stop(sig,frame): raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(sig,stop)
with (d/'console.log').open('wb') as console, (d/'run.log').open('w',buffering=1) as log:
    for s in socks: s.close()
    print(time.strftime('%Y-%m-%dT%H:%M:%S%z'),mode,p,q,file=log)
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=console,stderr=sp.STDOUT,start_new_session=True)
    try:
        print('pid',proc.pid,file=log)
        start=time.monotonic()
        def delay(t):
            while proc.poll() is None and time.monotonic()-start<t: time.sleep(.25)
        if mode=='lan':
            delay(79)
            if proc.poll() is None: sp.run(['bash',str(O/'probe-ip.sh'),str(d)])
        delay(seconds)
        if proc.poll() is None:
            with (d/'ss-host.txt').open('wb') as host:
                sp.run(['ss','-lntp',f'( sport = :{p} or sport = :{q} )'],stdout=host,stderr=sp.STDOUT)
            for scheme,port in [('http',p),('https',q)]:
                curl=['curl','-q','--noproxy','*','--connect-timeout',('12' if mode=='lan' else '3'),'--max-time',('25' if mode=='lan' else '6'),'--http1.1','--raw','-v','-H','Host: fritz.box','-H','Connection: close','-i']
                if scheme=='https': curl+=['-k']
                curl+=[f'{scheme}://127.0.0.1:{port}/']
                print(time.strftime('%T'),shlex.join(curl),file=log)
                with (d/(scheme+'.raw')).open('wb') as resp, (d/(scheme+'.stderr')).open('wb') as err:
                    r=sp.run(curl,stdout=resp,stderr=err)
                    print('curl exit',r.returncode,'bytes',resp.tell(),file=log)
            delay(time.monotonic()-start+2)
    finally:
        if proc.poll() is None:
            print('stopping pid',proc.pid,file=log)
            proc.terminate()
            try: proc.wait(5)
            except sp.TimeoutExpired: proc.kill(); proc.wait()
        print('qemu exit',proc.wait(),time.strftime('%Y-%m-%dT%H:%M:%S%z'),file=log)
raw=(d/'console.log').read_bytes()
(d/'netstat.txt').write_bytes(b''.join(re.findall(rb'=== LAB NETSTAT ===.*?=== LAB END NETSTAT ===[\r\n]*',raw,flags=re.S)))
with (d/'probes.txt').open('wb') as f:
    for proto in ('http','https','ip-host'):
        for ext in ('stderr','raw'):
            h=d/(proto+'.'+ext)
            if h.exists():
                f.write(b'=== '+h.name.encode()+b' ===\n'+h.read_bytes()+b'\n')
print((d/'run.log').read_text())
