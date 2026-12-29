"""Run one QEMU guest and loopback curl in the same isolated network namespace."""
import os,sys,subprocess as sp,time,signal,socket,shlex,re,json,datetime
from pathlib import Path
w=Path(os.environ['W'])
d=Path(sys.argv[1])
k=Path(os.environ['KDIR'])/'vmlinuz-6.1.0-50-armmp'
def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def stop(*args): raise SystemExit(143)
for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
def allocate():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
ports={}
for guest in (80,443,8080):
    n=allocate()
    while n in ports.values(): n=allocate()
    ports[guest]=n
net='user,id=n0,restrict=on,net=192.168.0.0/24,host=192.168.0.2'+''.join(',hostfwd=tcp:127.0.0.1:%d-192.168.0.1:%d'%(h,g) for g,h in ports.items())
argv=['/usr/bin/qemu-system-arm','-name','B08-08-virt','-machine','virt,highmem=off','-accel','tcg','-cpu','cortex-a15','-m','768','-smp','1','-display','none','-serial','stdio','-monitor','none','-no-reboot','-kernel',str(k),'-initrd',str(w/'boot.cpio'),'-append','console=ttyAMA0,115200 rdinit=/lab/start loglevel=7 panic=-1','-netdev',net,'-device','virtio-net-device,netdev=n0']
extended=sys.argv[2] in ('extended','display','full')
if sys.argv[2]=='display': argv[argv.index('-append')+1]+=' startType=0'
if extended: argv+=['-dtb',str(w/'virt-fb.dtb')]
(d/'qemu.command').write_text(shlex.join(argv)+'\n')
meta={'start':now(),'ports_guest_to_local':ports,'curl':[]}
log=d/'console.log'
def probe(tag):
    for g,h in ports.items():
        proto='https' if g==443 else 'http'
        cmd=['/usr/bin/curl','-q','--noproxy','*','-iv','--raw','--http1.1','--connect-timeout','2','--max-time','3','-H','Host: 192.168.0.1','-H','Connection: close']
        if g==443: cmd+=['-k']
        cmd+=['%s://127.0.0.1:%d/'%(proto,h)]
        r=sp.run(cmd,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE)
        stem='curl-%d-%d'%(tag,g)
        (d/(stem+'.stdout')).write_bytes(r.stdout)
        (d/(stem+'.stderr')).write_bytes(r.stderr)
        meta['curl'].append(dict(stage=tag,guest=g,returncode=r.returncode,response_bytes=len(r.stdout),time=now()))
        with (d/'probes.txt').open('ab') as f:
            f.write(('\n=== %s stage %d guest %d ===\n$ %s\n--- stderr ---\n'%(now(),tag,g,shlex.join(cmd))).encode())
            f.write(r.stderr+b'\n--- stdout ---\n'+r.stdout+('\nrc=%d bytes=%d\n'%(r.returncode,len(r.stdout))).encode())
with log.open('wb') as out,(d/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(argv,stdin=sp.DEVNULL,stdout=out,stderr=err)
    try:
        meta['pid_in_namespace']=proc.pid
        deadline=time.monotonic()+(230 if extended else 95)
        stage=1
        while proc.poll() is None:
            data=log.read_bytes()
            if b'B08-08 PROBE %d'%stage in data and stage<=(4 if extended else 2):
                probe(stage)
                stage+=1
            if b'Kernel panic - not syncing' in data:
                meta['panic']=True
                time.sleep(1)
                break
            if time.monotonic()>deadline or len(data)>8388608:
                meta['limit']='time or log size'
                break
            time.sleep(.25)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(5)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        meta.update(qemu_rc=proc.wait(),end=now())
        data=log.read_bytes()
        meta['finished']=b'B08-08 FINISHED' in data
        for name,pattern in [('trace.txt',rb'=== TRACE (\w+) ===.*?=== END TRACE \1 ===\r*\n'),('unix.txt',rb'=== UNIX (\w+) ===.*?=== END UNIX \1 ===\r*\n'),('devices.txt',rb'=== DEVICE STATE (\w+) ===.*?=== END DEVICE STATE \1 ===\r*\n'),('netstat.txt',rb'=== NETSTAT (\w+) ===.*?=== END NETSTAT \1 ===\r*\n'),('system.txt',rb'=== SYSTEM (\w+) ===.*?=== END SYSTEM \1 ===\r*\n'),('dmesg.log',rb'=== DMESG ===.*?=== END DMESG ===\r*\n')]:
            matches=list(re.finditer(pattern,data,re.S))
            if matches: (d/name).write_bytes(b''.join(m[0] for m in matches))
        s=json.dumps(meta,indent=2)
        (d/'vm.json').write_text(s+'\n')
        print(s)
