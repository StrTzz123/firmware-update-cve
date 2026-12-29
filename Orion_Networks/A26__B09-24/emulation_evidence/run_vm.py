#!/usr/bin/env python3
"""Start exactly one isolated QEMU. Wait for it to exit before returning."""
import os, signal, json, time, socket, shlex, subprocess as sp, sys, datetime
from pathlib import Path
wd=Path.cwd()
work=wd/'_work'
out=wd/'out'
mode=sys.argv[1]
assert mode in ['native','raw','rawlong','stock','observe','check']
live=mode in ['observe','check']
stem={'native':'native-','raw':'raw-','rawlong':'rawlong-','stock':'stock-','observe':'','check':'check-'}[mode]
def output(label): return out/(stem+label)
def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def handle(sig,frame): raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,handle)
def alive():
    return sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines()
def others():
    return [line.split()[0] for line in alive() if 'B09-24-' not in line]
if any('B09-24-' in line or str(wd)+'/' in line for line in alive()):
    sys.exit('A VM for this run already exists')
console=output('console.log')
qmp=work/'ctl.sock'
qmp.unlink(missing_ok=True)
kernel=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
cmd=['qemu-system-mips','-name','B09-24-'+mode,'-M','malta','-cpu','24Kf','-m','128M' if mode in ('native','raw','rawlong') else '256M',
     '-nodefaults','-display','none','-monitor','none','-no-reboot','-serial','file:'+str(console),
     '-qmp','unix:'+str(qmp)+',server=on,wait=off','-pidfile',str(work/(mode+'.pid'))]
if mode=='native':
    cmd+=['-kernel',str(work/'orion.elf'),'-append','console=ttyS0,115200 loglevel=8 root=/dev/ram0','-nic','none']
elif mode in ('raw','rawlong'):
    if mode=='rawlong':
        cmd+=['-serial','file:'+str(output('serial1.log')),'-serial','file:'+str(output('serial2.log'))]
    (work/'empty-bios.bin').write_bytes(bytes(4096))
    cmd+=['-bios',str(work/'empty-bios.bin'),'-device',f'loader,file={work}/nos.raw,addr=0x1000,force-raw=on','-device','loader,addr=0xffffffff80210000,cpu-num=0','-nic','none']
else:
    cmd+=['-kernel',str(kernel),'-initrd',str(work/('ramdisk' if mode=='stock' else mode+'.cpio')),
          '-append','console=ttyS0,115200 rdinit=/init rootfstype=ramfs panic=-1 loglevel=7']
    if live:
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port=s.getsockname()[1]
        cmd+=['-netdev',f'user,id=lan,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
              '-device','pcnet,netdev=lan,mac=52:54:00:09:24:01']
    else: cmd+=['-nic','none']
log=output('vm.log').open('w',buffering=1)
def record(*args):
    print(now(),*args,file=log)
    print(now(),*args,flush=True)
record('exec',shlex.join(cmd))
record('unrelated QEMU PIDs at start',others())
def net_snapshot():
    with output('host-ss.txt').open('ab') as f:
        f.write((now()+f' ss -lntp sport = :{port}\n').encode()); f.flush()
        sp.run(['ss','-lntp','sport','=',':'+str(port)],stdout=f,stderr=sp.STDOUT)
def probe():
    global probed
    net_snapshot()
    args=['curl','-q','--noproxy','*','--http1.1','--raw','-sS','-i','-v',
          '-H','Host: 192.168.0.1','-H','Connection: close','--connect-timeout','3','--max-time','7',
          'http://127.0.0.1:'+str(port)+'/']
    record('exec',shlex.join(args))
    with output('probes.txt').open('wb') as err, output('http.raw').open('wb') as resp:
        cp=sp.run(args,stdout=resp,stderr=err,timeout=10)
    record('curl exit',cp.returncode,'HTTP response bytes',output('http.raw').stat().st_size)
    probed=True
def snap_regs():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2); s.connect(str(qmp))
        stream=s.makefile('rb')
        json.loads(stream.readline())
        for obj in [{'execute':'qmp_capabilities'},{'execute':'human-monitor-command','arguments':{'command-line':'info registers'}}]:
            s.sendall(json.dumps(obj).encode()+b'\n')
            while True:
                r=json.loads(stream.readline())
                if 'event' not in r: break
        with output('registers.txt').open('a') as f: print(now(),r.get('return',r),file=f)
for label in ['registers.txt','host-ss.txt']:
    output(label).unlink(missing_ok=True)
probed=False
start=time.monotonic()
elapsed=lambda: time.monotonic()-start
markers=[5.,12.,22.,32.,39.] if mode=='rawlong' else [1.0,4.0,8.0]
with output('qemu.stderr').open('wb') as err:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    try:
        record('started PID',proc.pid)
        limit={'native':10,'raw':10,'rawlong':42,'stock':36,'observe':75,'check':180}[mode]
        while proc.poll() is None and elapsed()<limit:
            time.sleep(.25)
            if console.exists() and console.stat().st_size>1024*1024:
                record('console >1 MiB, stopping repetitive output')
                break
            if mode in ('native','raw','rawlong') and markers and elapsed()>markers[0]:
                markers.pop(0)
                try: snap_regs()
                except (OSError,ValueError) as ex: record('register snapshot:',str(ex))
            if live and console.exists():
                data=console.read_bytes()
                if not probed and b'=== CURL NOW ===' in data: probe()
                if b'=== OBSERVER DONE ===' in data:
                    time.sleep(.5)
                    record('observation complete')
                    break
        if proc.poll() is None and elapsed()>=limit: record('timed observation complete',limit,'s')
    finally:
        if proc.poll() is None:
            record('terminating owned process',proc.pid)
            proc.terminate()
            try: proc.wait(timeout=5)
            except sp.TimeoutExpired: proc.kill(); proc.wait()
        record('wait status',proc.returncode,'elapsed %.2fs'%elapsed())
        assert all(line.split()[0]!=str(proc.pid) for line in alive())
        record('pgrep -a qemu-system: owned PID gone, unrelated PIDs',others())
        if live and probed: net_snapshot()
if live and not probed: record('guest did not reach probe marker')
if not console.exists() or not console.stat().st_size: record('no serial output')
