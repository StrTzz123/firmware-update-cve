"""One offline system VM, output-only serial channels and GET / on local forwards."""
import json, os, re, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path
from datetime import datetime
base=Path(os.environ['BASE'])
mode=sys.argv[1]
out=base/'out'/mode
work=base/'_work'
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')
def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):
    signal.signal(sig,stop)
socks=[socket.socket() for _ in range(2)]
for s in socks: s.bind(('127.0.0.1',0))
ports={p:s.getsockname()[1] for p,s in zip([80,443],socks)}
net='user,id=lab,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart=192.168.76.10'
for port,hp in ports.items():
    net+=f',hostfwd=tcp:127.0.0.1:{hp}-192.168.76.10:{port}'
cmd=['qemu-system-arm','-name','B08-19-'+mode,'-machine','virt,highmem=off','-cpu','cortex-a15','-accel','tcg,thread=multi','-smp','2','-m','512M','-nodefaults','-display','none','-monitor','none','-no-reboot',
     '-kernel',str(kernel),'-initrd',str(work/'boot.cpio'),'-append','console=ttyAMA0,115200 rdinit=/lab/start net.ifnames=0 loglevel=7 panic=-1',
     '-netdev',net,'-device','virtio-net-device,netdev=lab,mac=52:54:00:08:19:01',
     '-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0',
     '-device','virtio-serial-device,id=vserial','-chardev',f'file,id=diag,path={out}/guest.log','-device','virtserialport,chardev=diag,name=lab.diag',
     '-serial',f'file:{out}/console.log','-pidfile',str(work/'qemu.pid')]
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
meta={'start':stamp(),'mode':mode,'guest_ip':'192.168.76.10','guest_port_to_loopback':ports,'probes':[]}
def save():
    (out/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def probe(tag):
    with (out/'host-ss.txt').open('ab') as ss:
        ss.write((stamp()+' '+tag+'\n').encode()); ss.flush()
        sp.run(['ss','-lntp',f'( sport = :{ports[80]} or sport = :{ports[443]} )'],stdout=ss,stderr=ss)
    for port,proto in [(80,'http'),(443,'https')]:
        name=tag+'-'+proto
        target=f'{proto}://127.0.0.1:{ports[port]}/'
        args=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','5','-i','-sS','-v']
        if port==443: args+=['-k']
        args+=[target]
        res=sp.run(args,capture_output=True,timeout=9)
        (out/(name+'.response')).write_bytes(res.stdout)
        (out/(name+'.stderr')).write_bytes(res.stderr)
        with (out/'probes.txt').open('ab') as f:
            f.write(f'\n=== {stamp()} {tag} ===\n$ {shlex.join(args)}\n[stderr]\n'.encode()+res.stderr+b'\n[stdout]\n'+res.stdout+f'\n[exit={res.returncode}]\n'.encode())
        meta['probes'].append(dict(time=stamp(),tag=tag,url=target,rc=res.returncode,status=res.stdout.split(b'\r\n',1)[0][:120].decode('latin1'),bytes=len(res.stdout)))
        save()
def readlog(filename):
    p=out/filename
    return p.read_bytes() if p.is_file() else b''
for name in ('guest.log','console.log','host-ss.txt','probes.txt'):
    (out/name).write_bytes(b'')
for s in socks: s.close()
with (out/'qemu.log').open('wb') as err:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=err,start_new_session=True)
    try:
        meta['pid']=proc.pid
        save()
        start=time.monotonic()
        seen=set()
        while proc.poll() is None and time.monotonic()-start<115:
            data=readlog('guest.log') or readlog('console.log')
            for tag in re.findall(rb'=== PROBE ([a-z0-9_]+) ===',data):
                if tag not in seen:
                    seen.add(tag)
                    probe(tag.decode())
            if b'=== COMPLETE ===' in data:
                meta['stop_reason']='observer complete'
                break
            if not seen and time.monotonic()-start>55:
                probe('timeout'); seen.add(b'timeout')
            time.sleep(.4)
    finally:
        meta.setdefault('stop_reason','guest exited' if proc.poll() is not None else 'timeout or interrupted')
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(6)
            except sp.TimeoutExpired: proc.kill()
        meta.update(end=stamp(),exit=proc.wait())
        save()
        data=readlog('guest.log') or readlog('console.log')
        parts=re.findall(rb'=== NETSTAT .*?=== ENDNET [^\r\n]+ ===',data,re.S)
        (out/'netstat.txt').write_bytes(b'\n'.join(parts)+b'\n')
        print(json.dumps(meta,indent=2))
