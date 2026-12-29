#!/usr/bin/env python3
"""One ARM system at a time. Never signal by process name."""
import pathlib, os, shlex, time, subprocess as sp, socket, json, signal, re, sys, datetime, fcntl
from pathlib import Path
D=Path.cwd()
W=D/'_work'
O=Path(os.environ.get('B09_OUTPUT',D/'out'))/sys.argv[1]
O.mkdir(exist_ok=False)
lock=(W/'vm.lock').open('w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
K=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
uart=(sys.argv[1]=='uart')
guest='192.168.168.168' if uart else '192.168.76.10'
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def ports():
    with socket.socket() as a, socket.socket() as b:
        for s in a,b: s.bind(('127.0.0.1',0))
        return {80:a.getsockname()[1],443:b.getsockname()[1]}
mapping=ports()
net='user,id=lan,restrict=on,ipv6=off,net=192.168.76.0/24,host=192.168.76.2,dhcpstart='+guest
if uart: net=net.replace('192.168.76.','192.168.168.')
for g,h in mapping.items(): net+=f',hostfwd=tcp:127.0.0.1:{h}-{guest}:{g}'
cmd=['qemu-system-arm','-name','B09-01-lab','-M','virt,highmem=off','-cpu','cortex-a15','-m','768M','-smp','2','-accel','tcg','-display','none','-monitor','none','-nodefaults','-no-reboot',
     '-kernel',str(K),'-initrd',str(W/'boot.cpio'),
     '-append','console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs net.ifnames=0 panic=-1 loglevel=7',
     '-serial','file:'+str(O/'console.log'),'-chardev','file,id=diag,path='+str(O/'guest.log'),
     '-device','virtio-serial-device','-device','virtconsole,chardev=diag','-device','virtio-rng-device',
     '-netdev','hubport,id=other,hubid=1','-device','virtio-net-device,netdev=other,mac=52:54:00:09:01:02',
     '-netdev',net,'-device','virtio-net-device,netdev=lan,mac=52:54:00:09:01:01',
     '-pidfile',str(W/'qemu.pid')]
if uart:
    cmd += ['-device','pci-bridge,id=labpci,chassis_nr=1']
    for i in range(5):
        cmd += ['-chardev',f'null,id=tty{i}','-device',f'pci-serial,chardev=tty{i},bus=labpci,addr={i+1}']
(O/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
info={'start_utc':now(),'guest_ip':guest,'host':'127.0.0.1','guest_to_host':mapping,'curl':[]}
def flush(): (O/'run.json').write_text(json.dumps(info,indent=2)+'\n')
def probe(label,g):
    url=('https' if g==443 else 'http')+'://127.0.0.1:'+str(mapping[g])+'/'
    argv=['curl','-q','--noproxy','*','--http1.1','-sS','-i','--raw','--connect-timeout','2','--max-time','5','-H','Host: '+guest,'-H','Connection: close']
    if g==443: argv+=['-k']
    argv+=[url]
    stem=label+'-'+str(g)
    r={'utc':now(),'stage':label,'cmd':shlex.join(argv),'output':stem+'.http'}
    x=sp.run(argv,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,timeout=9)
    (O/(stem+'.http')).write_bytes(x.stdout)
    (O/(stem+'.stderr')).write_bytes(x.stderr)
    r.update(rc=x.returncode,bytes=len(x.stdout),status=x.stdout.split(b'\r\n')[0][:100].decode('latin1'))
    with (O/'probes.txt').open('ab') as f:
        f.write(('\n=== '+label+' '+r['utc']+' ===\n$ '+r['cmd']+'\n').encode()+x.stdout+x.stderr+('\n[curl exit %d]\n'%x.returncode).encode())
    info['curl'].append(r)
    flush()
def stop(signalno,frame): raise InterruptedError(signalno)
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(sig,stop)
with (O/'qemu.log').open('wb') as log:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    try:
        info['pid']=p.pid
        flush()
        start=time.monotonic()
        done=set()
        info['stop_reason']='time limit'
        limit=210 if uart else (145 if sys.argv[1] in ('bus','gpio') else 110)
        while time.monotonic()-start<limit:
            if p.poll()!=None:
                info['stop_reason']='QEMU exited'
                break
            diag=(O/'guest.log')
            if not diag.exists() or diag.stat().st_size==0: diag=O/'console.log'
            buf=diag.read_bytes() if diag.exists() else b''
            for found in re.finditer(rb'=== NETSTAT (\w+) ===\r?\n(.*?)=== ENDNET \1 ===',buf,re.S):
                name=found[1].decode()
                if name in done: continue
                done.add(name)
                with (O/'netstat.txt').open('ab') as f: f.write(found[0]+b'\n')
                if name!='early' and p.poll()==None:
                    probe(name,80)
                    if re.search(rb':443\s+.*LISTEN',found[2]): probe(name,443)
            if b'=== DONE ===' in buf:
                info['stop_reason']='observer finished'
                break
            time.sleep(.4)
    finally:
        if p.poll()==None:
            p.terminate()
            try: p.wait(timeout=7)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        info.update(qemu_exit=p.wait(),end_utc=now())
        flush()
print((O/'run.json').read_text())
