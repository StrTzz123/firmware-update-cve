#!/usr/bin/env python3
"""One QEMU instance, local-only port forwards, staged GET /, bounded cleanup."""
from pathlib import Path
import json, os, shlex, socket, subprocess as sp, sys, time
w=Path(os.environ['W'])
o=Path(os.environ['O'])/sys.argv[1]
o.mkdir(exist_ok=True)
ip='192.168.76.10'
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
a,b=port(),port()
while a==b: b=port()
net=f'user,id=lab,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart={ip},hostfwd=tcp:127.0.0.1:{a}-{ip}:80,hostfwd=tcp:127.0.0.1:{b}-{ip}:443'
arm7=sys.argv[1]=='baseline'
q=['qemu-system-arm' if sys.argv[1]!='a53' else 'qemu-system-aarch64','-name','B08-13-'+sys.argv[1],'-M','virt,highmem=off','-cpu','cortex-a15' if arm7 else ('cortex-a53,aarch64=off' if sys.argv[1]=='a53' else 'max'),'-smp','2','-m','768M','-accel','tcg,thread=multi','-nodefaults','-display','none','-no-reboot','-monitor','none','-kernel',os.environ['KERNEL'],'-initrd',str(w/'boot.cpio'),'-append','console=ttyAMA0,115200 rdinit=/lab/start loglevel=7 panic=-1 net.ifnames=0','-serial','file:'+str(o/'console.log'),'-pidfile',str(w/'run.pid'),'-netdev',net,'-device','virtio-net-device,netdev=lab,mac=52:54:00:08:13:01','-object','rng-random,id=rng,filename=/dev/urandom','-device','virtio-rng-device,rng=rng','-device','virtio-serial-device,id=vs','-chardev','file,id=diag,path='+str(o/'guest.log'),'-device','virtserialport,chardev=diag,name=lab.diag']
(o/'qemu-command.txt').write_text(shlex.join(q)+'\n')
meta=dict(guest_ip=ip,host='127.0.0.1',forwards={'80':a,'443':b},probes=[])
start=time.monotonic()
def elapsed(): return round(time.monotonic()-start,3)
def log(s):
    print(f'{elapsed():.3f} {s}',flush=True)
    with (o/'times.log').open('a') as f: print(f'{elapsed():.3f} {s}',file=f)
def status():
    (o/'result.json').write_text(json.dumps(meta,indent=2)+'\n')
def curl(tag,scheme,p):
    name=f'{tag}-{scheme}'
    url=f'{scheme}://127.0.0.1:{p}/'
    args=['curl','-q','--noproxy','*','-sS','-i','--connect-timeout','2','--max-time','5','-H','Host: '+ip,'-H','Connection: close']
    if scheme=='https': args+=['-k']
    args+=[url]
    log(shlex.join(args))
    res=sp.run(args,capture_output=True)
    (o/(name+'.raw')).write_bytes(res.stdout)
    (o/(name+'.stderr')).write_bytes(res.stderr)
    with (o/'probes.txt').open('ab') as f:
        f.write(('\n### '+name+' '+shlex.join(args)+'\n').encode()+res.stdout+res.stderr)
    first=res.stdout.split(b'\r\n',1)[0].decode('latin1')[:120]
    meta['probes'].append(dict(time=elapsed(),tag=name,url=url,exit=res.returncode,bytes=len(res.stdout),status=first,error=res.stderr.decode(errors='replace')))
    log(f'{name} rc={res.returncode} {first} bytes={len(res.stdout)}')
    status()
def read(name):
    path=o/name
    return path.read_bytes() if path.is_file() else b''
with (o/'qemu.log').open('wb') as stream:
    vm=sp.Popen(q,stdin=sp.DEVNULL,stdout=stream,stderr=sp.STDOUT)
    try:
        meta['pid']=vm.pid
        log(f'pid={vm.pid} 80->{a} 443->{b}')
        status()
        done=set()
        while vm.poll() is None and elapsed()<(100 if arm7 else 170):
            snap=read('guest.log') or read('console.log')
            for phase in ['normal','late','final']:
                if phase in done or ('=== END '+phase+' ===').encode() not in snap: continue
                done.add(phase)
                with (o/'host-ss.txt').open('ab') as f:
                    f.write(sp.check_output(['ss','-H','-lntp',f'( sport = :{a} or sport = :{b} )']))
                curl(phase,'http',a)
                if vm.poll() is None: curl(phase,'https',b)
            if b'Kernel panic - not syncing' in snap: break
            time.sleep(.3)
    finally:
        if vm.poll() is None:
            log('stopping QEMU')
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        meta.update(exit=vm.returncode,seconds=elapsed())
        status()
        log(f'QEMU exit={vm.returncode}')
        snap=read('guest.log') or read('console.log')
        import re
        with (o/'netstat.txt').open('wb') as f:
            for m in re.finditer(rb'=== (\w+) ===\r?\n.*?--- listening ---\r?\n(.*?)--- tcp ---',snap,re.S):
                f.write(b'=== '+m[1]+b' ===\n'+m[2])
