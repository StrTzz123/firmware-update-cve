#!/usr/bin/env python3
"""One foreground QEMU, user networking restricted to loopback forwards, timed serial capture."""
import sys, socket, subprocess as sp, time, signal, shlex, os, re
from pathlib import Path
base=Path.home()/'lab_runs/B13-20'
os.chdir(base)
tag=sys.argv[1]
results=Path(os.environ.get('B13_RESULTS',base/'out'))
out=results if tag=='main' else results/tag
out.mkdir(exist_ok=True)
K=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
hp=port()
net=f'user,id=n0,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,hostfwd=tcp:127.0.0.1:{hp}-10.0.2.15:80'
cmd=['qemu-system-arm','-M','virt,highmem=off','-accel','tcg','-cpu','cortex-a15','-m','512M','-smp','1',
     '-display','none','-monitor','none','-serial','stdio','-no-reboot',
     '-kernel',str(K),'-initrd',f'_work/{tag}.cpio.gz','-append','console=ttyAMA0,115200 rdinit=/init panic=-1 loglevel=7',
     '-netdev',net,'-device','virtio-net-device,netdev=n0']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
(out/'host_port').write_text(str(hp)+'\n')
def stop(*args): raise SystemExit(128+args[0])
for sig in [signal.SIGHUP,signal.SIGTERM]: signal.signal(sig,stop)
start=time.monotonic()
def elapsed():return round(time.monotonic()-start,2)
log=out/'console.log'
def send(s):
    if vm.poll() is None:
        print(elapsed(),'serial:',s,flush=True)
        vm.stdin.write((s+'\n').encode()); vm.stdin.flush()
def wait(t):
    until=time.monotonic()+t
    while time.monotonic()<until and vm.poll() is None:
        time.sleep(.25)
def probe(label, path='/'):
    args=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','5','--http1.1','-i','-sS','-H','Connection: close',f'http://127.0.0.1:{hp}{path}']
    ret=sp.run(args,capture_output=True)
    (out/(label+'.http')).write_bytes(ret.stdout)
    (out/(label+'.stderr')).write_bytes(ret.stderr)
    print(elapsed(),label,ret.returncode,ret.stdout[:80],ret.stderr[:100],flush=True)
    with (out/'probes.txt').open('ab') as f:
        f.write((f'\n--- {label} t={elapsed()}s ---\n$ '+shlex.join(args)+'\n').encode())
        f.write(ret.stdout); f.write(ret.stderr);f.write(f'\n[curl exit {ret.returncode}]\n'.encode())
    return ret.stdout.startswith(b'HTTP/')
def snap(label):
    send('/lab/status '+label)
    wait(1)
    with (out/'ss-host.txt').open('ab') as f:
        sp.run(['ss','-lntp',f'sport = :{hp}'],stdout=f,stderr=sp.STDOUT)
for file in ('probes.txt','ss-host.txt'): (out/file).write_bytes(b'')
with log.open('wb') as serial:
    vm=sp.Popen(cmd,stdin=sp.PIPE,stdout=serial,stderr=sp.STDOUT)
    print(time.strftime('%FT%T%z'), tag,vm.pid,hp,flush=True)
    try:
        while vm.poll() is None and elapsed()<35:
            data=log.read_bytes()
            if b'Built-in commands' in data or b'# ' in data[-2000:] and b'rcS ===' in data or b'Start Dropbear' in data: break
            wait(.5)
        wait(3)
        if vm.poll() is None:
            snap('early')
            probe('early')
            wait(14)
            snap('normal')
            got=probe('normal')
            for n in range(1,10):
                if vm.poll() is not None: break
                wait(12)
                if vm.poll() is not None: break
                snap('t'+str(n))
                if probe('root'+str(n)):
                    if got:
                        probe('login','/login.html')
                        break
                    got=True
            snap('final')
            send('ls -l /MainEventLoopRun /core /var/www/login.html; cat /var/log/mtfs_log.txt; tail -n 30 /var/log/messages')
            wait(2)
            send('echo === LOG-END ===')
            wait(1)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=5)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        print(time.strftime('%FT%T%z'),elapsed(),'qemu exit',vm.returncode,flush=True)
raw=log.read_bytes()
with (out/'netstat.txt').open('wb') as f:
    for m in re.finditer(rb'=== NET (\w+) ===.*?=== ENDNET \1 ===\r*\n',raw,re.S): f.write(m.group())
with (out/'after-qemu.txt').open('wb') as f:
    s=sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE)
    for line in s.stdout.splitlines(): f.write(b' '.join(line.split()[:2])+b'\n')
    print('pgrep -a qemu-system exit',s.returncode,flush=True)

