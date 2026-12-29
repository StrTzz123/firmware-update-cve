#!/usr/bin/env python3
import socket, sys, signal, shlex, subprocess as sp, os, time, pathlib, json, re, hashlib, datetime
P=pathlib.Path
b=P.cwd()
w=b/'_work'
o=b/'out'
if len(sys.argv)>1:
    o=o/sys.argv[1]
    o.mkdir(exist_ok=True)
def stamp(): return datetime.datetime.now().astimezone().isoformat()
def interrupted(*args): raise KeyboardInterrupt
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,interrupted)
def sockets():
    pairs={}
    with socket.socket() as s,socket.socket() as t:
        for a,g in [(s,80),(t,443)]:
            a.bind(('127.0.0.1',0))
            pairs[g]=a.getsockname()[1]
    return pairs
fwd=sockets()
guest='192.168.0.32'
nic='user,id=lab,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dhcpstart='+guest
for g,h in fwd.items(): nic+=f',hostfwd=tcp:127.0.0.1:{h}-{guest}:{g}'
cmd=['/usr/bin/qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','768M','-smp','1',
     '-accel','tcg,thread=single','-nodefaults','-display','none','-monitor','none','-no-reboot',
     '-serial','stdio','-pidfile',str(w/'arm.pid'),'-kernel',str(P.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'),
     '-initrd',str(w/'ramfs.cpio'),'-append','console=ttyAMA0,115200 rdinit=/lab/start rootfstype=ramfs loglevel=7 panic=-1 net.ifnames=0',
     '-netdev',nic,'-device','virtio-net-device,netdev=lab,mac=52:54:00:02:02:32',
     '-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0',
     '-device','virtio-serial-device,id=vserial0','-chardev',f'file,id=diag,path={o}/guest.log',
     '-device','virtserialport,chardev=diag,name=lab.diag']
(o/'qemu-command.txt').write_text(shlex.join(cmd)+'\n')
def check():
    a=sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
    return [line.split()[0] for line in a.stdout.splitlines() if str(b)+'/' in line]
if check(): raise SystemExit("B02-02 instance already running")
s={'start':stamp(),'host_port':fwd[80],'guest_ip':guest,'port_forwards':fwd}
log=o/'console.log'
report=o/'guest.log'
def collect():
    return report.read_bytes() if report.exists() and report.stat().st_size else log.read_bytes()
with log.open('wb') as console:
    p=sp.Popen(cmd,stdout=console,stderr=sp.STDOUT,stdin=sp.DEVNULL)
    s['pid']=p.pid
    print(stamp(),p.pid,fwd,flush=True)
    try:
        end=time.monotonic()+180
        while p.poll() is None and time.monotonic()<end:
            buf=log.read_bytes()
            if b'=== END final ===' in collect() or b'Kernel panic' in buf or len(buf)>12000000: break
            time.sleep(1)
        raw=collect()
        for tag in (b'early',b'final'):
            mark=b'=== NETSTAT '+tag+b' ==='
            if mark in raw:
                net=raw.split(mark,1)[1].split(b'=== ENDNET '+tag,1)[0].split(b'\n',1)[-1]
                (o/('netstat.txt' if tag==b'final' else 'early-netstat.txt')).write_bytes(net)
        if p.poll() is None and b'Kernel panic' not in log.read_bytes():
            host=sp.run(['ss','-ltnp','sport','=',str(fwd[80]),'or','sport','=',str(fwd[443])],stdout=sp.PIPE,stderr=sp.STDOUT)
            (o/'host-ss.txt').write_bytes(host.stdout)
            s['probes']=[]
            for scheme,g in [('http',80),('https',443)]:
                if g==443 and b':443 ' not in raw: continue
                u=f'{scheme}://127.0.0.1:{fwd[g]}/'
                args=['curl','-q','--noproxy','*','-sS','-i','--http1.1','--raw','--connect-timeout','4','--max-time','14','-H','Host: '+guest,'-H','Connection: close']
                if scheme=='https': args+=['--cacert',str(w/'test.pem')]
                args.append(u)
                print(shlex.join(args),flush=True)
                result=sp.run(args,capture_output=True)
                stem='probes' if g==80 else 'probes-https'
                (o/(stem+'.txt')).write_bytes(result.stdout)
                (o/(stem+'.stderr')).write_bytes(result.stderr)
                content=result.stdout.partition(b'\r\n\r\n')[-1]
                login=(w/'rootfs/usr/local/modules/web/pages/login.html').read_bytes()
                s['probes'].append(dict(cmd=shlex.join(args),exit_code=result.returncode,
                    status=result.stdout.partition(b'\r\n')[0].decode('latin1')[:160],bytes=len(result.stdout),body_bytes=len(content),
                    login_html_match=login==content,body_sha256=hashlib.sha256(content).hexdigest()))
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=5)
            except sp.TimeoutExpired: p.kill(); p.wait()
            s['stopped_by_runner']=True
        s.update(exit_code=p.wait(),end=stamp(),remaining_pids=check())
        (o/'run.json').write_text(json.dumps(s,indent=2)+'\n')
        print(json.dumps(s,indent=2))
