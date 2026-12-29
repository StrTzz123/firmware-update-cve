"""Run a single TCG instance. Host sockets restricted to loopback, no guest outbound access."""
from pathlib import Path
import os,sys,fcntl,subprocess as sp,socket,time,shlex,signal,ctypes,datetime
W,O=map(lambda k:Path(os.environ[k]),('W','O'))
mode=sys.argv[1]
native=mode=='vendor'
longrun=mode=='virt'
fixed=mode in ('virt','detail','app')
prefix='' if mode=='virt' else mode+'-'
def path(s): return O/(prefix+s)
lock=open(W/'vm.lock','w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def clock(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def exit_on_signal(*args): raise SystemExit(130)
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,exit_on_signal)
def pdeath(): ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)
console=path('console.log')
console.write_bytes(b'')
kernel=W/'zImage' if native else Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
cmd=['qemu-system-arm','-M','vexpress-a15' if native else ('virt,highmem=off' if fixed else 'virt'),'-cpu','cortex-a15','-m','256M','-smp','1','-accel','tcg','-no-reboot','-nodefaults','-display','none','-monitor','none','-serial','file:'+str(console),'-kernel',str(kernel),'-initrd',str(W/(mode+'.cpio.gz')),'-append','mem=256M console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=0']
if native:
    cmd+=['-nic','none','-audio','none']
else:
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    subnet='net=192.168.1.0/24,host=192.168.1.1,dhcpstart=192.168.1.10,' if fixed else ''
    ip='192.168.1.10' if fixed else '10.0.2.15'
    cmd+=['-netdev',f'user,id=n1,restrict=on,ipv6=off,{subnet}hostfwd=tcp:127.0.0.1:{port}-{ip}:80','-device','virtio-net-device,netdev=n1']
def run_probe(tag):
    ss=['ss','-lntp','sport','=',str(port)]
    curl=['curl','-q','--noproxy','*','--http1.1','--raw','--include','--verbose','--connect-timeout','2','--max-time','5','-H','Connection: close',f'http://127.0.0.1:{port}/']
    with path('host-ss.txt').open('ab') as out:
        out.write((clock()+' '+shlex.join(ss)+'\n').encode());out.flush()
        check=sp.run(ss,stdout=sp.PIPE,stderr=sp.STDOUT).stdout
        out.write(check)
    if ('pid='+str(p.pid)+',').encode() not in check:
        print('No matching QEMU SS socket; skipped GET',flush=True)
        return
    with path('probes.txt').open('ab') as out:
        out.write((clock()+' '+tag+' '+shlex.join(curl)+'\n').encode()); out.flush()
        res=sp.run(curl,stdout=sp.PIPE,stderr=sp.PIPE)
        path(tag+'.http').write_bytes(res.stdout)
        path(tag+'.curl').write_bytes(res.stderr)
        out.write(res.stderr+res.stdout+(f'\nexit={res.returncode} bytes_stdout={len(res.stdout)}\n').encode())
    print(clock(),tag,'curl',res.returncode,len(res.stdout),flush=True)
if not native:
    for x in ['probes.txt','host-ss.txt']: path(x).write_bytes(b'')
print(clock(),shlex.join(cmd),flush=True)
with path('qemu.log').open('wb') as err:
    p=sp.Popen(cmd,cwd=W,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT,preexec_fn=pdeath)
    try:
        print('pid',p.pid,flush=True)
        t=time.monotonic()
        count=0
        while p.poll() is None:
            elapsed=time.monotonic()-t
            if elapsed>(12 if native else (190 if longrun else 70)):
                print('observation limit',elapsed,flush=True);break
            if console.stat().st_size>12*1024*1024:
                print('serial size limit',flush=True);break
            if not native:
                serial=console.read_bytes()
                thresholds=(48,95,165) if longrun else ((35,58) if fixed else (26,48))
                marker=f'LAB_NET_END {count+1}'.encode()
                if count<len(thresholds) and (marker in serial or elapsed>thresholds[count]):
                    count+=1
                    run_probe('get'+str(count))
                if b'LAB_DONE' in serial and count==len(thresholds): break
            time.sleep(.25)
    finally:
        if p.poll() is None:
            print(clock(),'stopping',p.pid,flush=True)
            p.terminate()
            try:p.wait(timeout=5)
            except sp.TimeoutExpired: p.kill();p.wait()
        print(clock(),'qemu return',p.returncode,'serial bytes',console.stat().st_size,flush=True)
if not native:
    import re
    raw=console.read_bytes()
    net=re.findall(rb'LAB_NET_BEGIN [0-9]+.*?LAB_NET_END [0-9]+[^\n]*\n',raw,re.S)
    path('netstat.txt').write_bytes(b''.join(net))
    diag=re.findall(rb'LAB_DIAG_BEGIN [0-9]+.*?LAB_DIAG_END [0-9]+[^\n]*\n',raw,re.S)
    path('guest.txt').write_bytes(b''.join(diag))
