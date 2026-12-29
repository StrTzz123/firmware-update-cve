#!/usr/bin/env python3
"""Run one disposable ARM VM. All block storage, including emulated MTD, is volatile."""
import os, sys, time, socket, signal, shlex, json, subprocess as sp, datetime, fcntl
from pathlib import Path
base = Path(__file__).resolve().parent.parent
out = base/'out'
work = base/'_work'
rev, mode = sys.argv[1:]
assert rev in ['R1','R2'] and mode in ('original','baseline','observe')
lock = (work/'vm.lock').open('w')
fcntl.flock(lock, fcntl.LOCK_EX)
logdir = Path(os.environ.get('B09_LOGDIR',out))
dest = logdir if rev == 'R1' else logdir/rev
if mode=="observe" and (dest/"curl.cmd").exists(): (dest/"curl.cmd").unlink()
if mode != 'observe':
    dest = dest/mode
dest.mkdir(exist_ok=True, parents=True)
os.chdir(work)
os.environ.update(HOME=str(work), TMPDIR=str(work/'tmp'), XDG_CACHE_HOME=str(work/'cache'))
vmname='B09-25-'+rev+'-'+mode
console=dest/'console.log'
console.write_bytes(b'')
pidfile=work/(vmname+'.pid')
args=['qemu-system-arm','-name',vmname,'-machine','virt,highmem=off','-accel','tcg','-cpu','cortex-a15',
      '-m','768M','-smp','1','-nodefaults','-display','none','-monitor','none','-no-reboot',
      '-serial','file:'+str(console),'-pidfile',str(pidfile)]
portmap={}
if mode=='original':
    args+=['-nic','none','-kernel',str(work/rev/'zImage'),'-append','console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=8 maxcpus=1 panic=-1']
    deadline=12
else:
    initrd=work/rev/'root.cpio'
    init='/init'
    line='console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 panic=-1 rootfstype=ramfs'
    if mode=='observe':
        initrd=work/rev/'observe.cpio'
        init='/lab/start'
        line+=' mtdparts="mtdram test device:1m(boot),1m(env),2m(config),16m(flash),-(ubifs)"'
        sockets=[socket.socket(),socket.socket()]
        net='user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24'
        for s,g in zip(sockets,[80,443]):
            s.bind(('127.0.0.1',0))
            p=s.getsockname()[1]
            portmap[g]=p
            net+=f',hostfwd=tcp:127.0.0.1:{p}-10.0.2.15:{g}'
        args+=['-netdev',net,'-device','virtio-net-device,netdev=lan,mac=52:54:00:09:25:0'+rev[-1]]
        for s in sockets: s.close()
    else:
        args+=['-nic','none']
        line+=' mtdram.total_size=0'
    args+=['-kernel',str(Path(os.environ.get('B09_KERNEL_DIR',out))/'virt-be.zImage'),'-initrd',str(initrd),'-append',line+' rdinit='+init]
    deadline=28 if mode=='baseline' else 135
def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
    signal.signal(sig,stop)
meta={'started':stamp(),'rev':rev,'mode':mode,'limit_seconds':deadline,'forward_guest_to_host':portmap,'argv':args}
(dest/'qemu.cmd').write_text(shlex.join(args)+'\n')
start=time.monotonic()
with (dest/'qemu.log').open('wb') as log:
    proc=sp.Popen(args,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    meta['pid']=proc.pid
    try:
        meta['stop']='time limit'
        attempted=False
        while time.monotonic()-start<deadline:
            if proc.poll() is not None:
                meta['stop']='QEMU exited'
                break
            time.sleep(0.5)
            data=console.read_bytes()
            if b'Kernel panic - not syncing' in data:
                meta['stop']='kernel panic'
                time.sleep(1)
                break
            if mode=='observe' and not attempted and (b'==== PROBE WINDOW ====' in data or time.monotonic()-start>105):
                attempted=True
                with (dest/'host-ss.txt').open('wb') as ss, (dest/'probes.txt').open('wb') as probes:
                    for g,h in portmap.items():
                        sp.run(['ss','-lntp','sport','=',str(h)],stdout=ss,stderr=sp.STDOUT)
                        url=('https' if g==443 else 'http')+f'://127.0.0.1:{h}/'
                        curl=['curl','-q','--noproxy','*','--http1.1','--verbose','--include','--raw','--no-progress-meter','--connect-timeout','3','--max-time','7']
                        if g==443: curl+=['-k']
                        curl.append(url)
                        with (dest/'curl.cmd').open('a') as record: print(stamp(), shlex.join(curl), file=record)
                        resp=sp.run(curl,stdout=probes,stderr=sp.STDOUT)
                        meta['curl_'+str(g)+'_exit']=resp.returncode
            if mode=='observe' and attempted and b'==== OBSERVER FINISHED ====' in data:
                meta['stop']='diagnostics complete'
                break
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=6)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        meta.update(ended=stamp(),returncode=proc.returncode,wall_seconds=round(time.monotonic()-start,2),console_bytes=console.stat().st_size)
        (dest/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(rev,mode,meta.get('stop'),meta['wall_seconds'],meta['console_bytes'],flush=True)
        with (dest/'qemu.after.txt').open('wb') as check:
            listing=sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE)
            assert listing.returncode in (0,1)
            check.writelines(line for line in listing.stdout.splitlines(True) if b'B09-25-' in line)
        assert vmname.encode() not in (dest/'qemu.after.txt').read_bytes()
if mode=='observe':
    data=console.read_bytes()
    for title,filename in [('NETSTAT','netstat.txt'),('STATUS','system.txt'),('DMESG','dmesg.log')]:
        import re
        sections=re.findall(rb'==== BEGIN '+title.encode()+rb' ====\r*\n(.*?)==== END '+title.encode()+rb' ====',data,re.S)
        if sections: (dest/filename).write_bytes(b''.join(sections))
