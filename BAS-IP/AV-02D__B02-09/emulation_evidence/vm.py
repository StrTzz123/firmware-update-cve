"""One bounded local-only ARM VM. Save UART as-is, plus marked sections and GET captures."""
from pathlib import Path
import os,sys,signal,time,socket,subprocess as sp,datetime,json,shlex,shutil,re,fcntl
base=Path.cwd()
assert base==Path.home()/'lab_runs/B02-09'
w=base/'_work'
lock=open(w/'vm.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
run=base/'out'/sys.argv[1]
assert run.parent==base/'out'
run.mkdir()
for part in ('init.sh','build.log','build.sh','vm.py'):
    src=Path(os.environ.get("EVIDENCE","out")) if part=="build.log" else base/"out"
    shutil.copyfile(src/part,run/part)
def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def audit(s):
    print(stamp(),s,flush=True)
def pg(stage):
    sm=sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
    assert sm.returncode in (0,1)
    hits=[l for l in sm.stdout.splitlines() if str(w)+'/' in l]
    audit(f'pgrep -a qemu-system [{stage}] task matches={len(hits)}; unrelated commands withheld')
    for i in hits: print(i,flush=True)
    return hits
assert not pg('before')
disk=w/'nandf.raw'
with open(disk,'wb') as d: d.truncate(192*1024*1024)
sp.run(['mkfs.ext4','-q','-F','-L','labdata',str(disk)],check=True)
def ports_for(services):
    held=[]
    for _ in services:
        s=socket.socket()
        s.bind(('127.0.0.1',0))
        held.append(s)
    return {g:s.getsockname()[1] for g,s in zip(services,held)}
ports=ports_for([80])
ip='192.168.1.90'
forward=','.join(f'hostfwd=tcp:127.0.0.1:{v}-{ip}:{k}' for k,v in ports.items())
(run/'ports.json').write_text(json.dumps(dict(guest=ip,guest_to_loopback=ports),indent=2)+'\n')
log=run/'console.log'
log.touch()
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-smp','2','-m','768M',
     '-accel','tcg,thread=multi','-display','none','-nodefaults','-no-reboot','-monitor','none',
     '-kernel',str(kernel),'-initrd',str(w/'boot.cpio.gz'),'-append',
     'console=ttyAMA0,115200 rdinit=/init rootfstype=ramfs loglevel=7 panic=-1 net.ifnames=0',
     '-pidfile',str(w/'vm.pid'),'-serial','file:'+str(log),
     '-drive',f'if=none,id=nandf,format=raw,file={disk}','-device','virtio-blk-device,drive=nandf',
     '-object','rng-random,filename=/dev/urandom,id=rng','-device','virtio-rng-device,rng=rng',
     '-netdev','user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,dhcpstart=192.168.1.90,'+forward,
     '-device','virtio-net-device,netdev=n0,mac=52:54:00:02:09:15']
(run/'qemu-command.txt').write_text(shlex.join(cmd)+'\n')
def probe(stage,port=80,path='/',suffix='root'):
    ssl=port==443
    url=f'{"https" if ssl else "http"}://127.0.0.1:{ports[port]}{path}'
    call=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','2','--max-time','5','--max-filesize','1048576','-sSvi','-H','Connection: close']+(['-k'] if ssl else [])+[url]
    res=sp.run(call,capture_output=True)
    stem=f'{stage}-{port}-{suffix}'
    (run/(stem+'.http')).write_bytes(res.stdout)
    (run/(stem+'.curl')).write_bytes(res.stderr)
    audit(f'{stem} curl rc={res.returncode}, {len(res.stdout)} bytes {res.stdout[:60]!r}')
    with open(run/'probes.txt','ab') as dst:
        dst.write(f'\n=== {stamp()} {stage} ===\n$ {shlex.join(call)}\n'.encode()+res.stderr+b'\n'+res.stdout+f'\n[curl rc={res.returncode}]\n'.encode())
    return res.stdout
def observe(stage,buf):
    sect=buf.split(f'=== NETSTAT {stage} ==='.encode())[-1].split(f'=== ENDNET {stage} ==='.encode())[0]
    with open(run/'netstat.txt','ab') as d:
        d.write(f'\n=== NETSTAT {stage} ==='.encode()+sect)
    local=sp.run(['ss','-lntp','(']+['sport','=',str(ports[80]),')'],capture_output=True)
    with open(run/'host-ss.txt','ab') as d:
        d.write(f'\n=== {stage} ===\n'.encode()+local.stdout+local.stderr)
    audit(f'{stage} netstat:\n'+sect.decode('utf-8','replace')[:1800])
    if not all(f'pid={vm.pid},'.encode() in row for row in local.stdout.splitlines()[1:]) or len(local.stdout.splitlines())!=2:
        audit('host forward ownership unconfirmed, skipped curl')
        return
    response=probe(stage)
    if stage=="settled" and response.startswith(b"HTTP/1.") and b" 200 " in response[:35]:
        for asset,suffix in [("manifest.json","manifest"),("css/app.5a73c6c0.css","css"),("static/device.js","device")]:
            if asset.encode() in response:
                probe(stage,80,"/"+asset,suffix)
def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]: signal.signal(sig,stop)
start=time.monotonic()
seen=set()
with open(run/'qemu.log','wb') as dest:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=dest,stderr=sp.STDOUT)
    try:
        audit(f'qemu pid={vm.pid} {ports}')
        while vm.poll() is None and time.monotonic()-start<140:
            time.sleep(.25)
            buf=log.read_bytes()
            for stage in re.findall(rb'=== READY (\w+) ===',buf):
                if stage not in seen:
                    seen.add(stage)
                    observe(stage.decode(),buf)
        if vm.poll() is None: audit('deadline reached')
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=8)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        audit(f'QEMU exited rc={vm.returncode} elapsed={time.monotonic()-start:.2f}s')
        assert not pg('after')
if not seen: sys.exit(2)
