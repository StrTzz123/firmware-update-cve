#!/usr/bin/env python3
"""Sequential, time-bounded QEMU TCG run of the unmodified RT-Thread image."""
import mmap,socket,struct
import os,sys,time,subprocess as sp,json,shlex,signal,threading,select
from pathlib import Path
R=Path(os.environ['RUN'])
O=Path(os.environ['OUT'])
label,board,cpu,ram=sys.argv[1:5]
D=O/label
D.mkdir(exist_ok=True)
name='B07-10-'+label
cmd=['qemu-system-arm','-name',name,'-M',board,'-cpu',cpu,'-m',ram,'-accel','tcg,thread=single',
     '-nodefaults','-display','none','-monitor','none','-serial','file:'+str(D/'console.log'),
     '-nic','none','-qmp','stdio','-no-reboot','-S',
     '-device',f'loader,file={R}/rtthread.bin,force-raw=on,addr=0xa0000000,cpu-num=0',
     '-d','in_asm,int,guest_errors',*sys.argv[5:]]
bridge=None
fds=()
if os.getenv("NETWORK")=="1":
    from bridge import Net
    bridge=Net(cmd,D)
    fds=(bridge.peer.fileno(),)
(D/'command.txt').write_text(shlex.join(cmd)+'\n')
def interrupted(*a): raise SystemExit(130)
for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]: signal.signal(sig,interrupted)
def drain():
    n=0
    tail=b''
    limit=2*1024*1024
    with (D/'trace.log').open('wb') as f:
        while True:
            b=os.read(p.stderr.fileno(),65536)
            if not b: break
            if n<limit: f.write(b[:limit-n])
            n+=len(b)
            if n>limit: tail=(tail+b)[-8192:]
        (D/'trace.bytes').write_text(str(n)+'\n')
        (D/'tail.log').write_bytes(tail)
def read():
    if not select.select([p.stdout],[],[],5)[0]: raise TimeoutError('QMP timeout')
    raw=p.stdout.readline()
    if not raw: raise RuntimeError('QEMU closed QMP. See trace.log')
    log.write(raw)
    return json.loads(raw)
def qmp(cmd,**args):
    p.stdin.write(json.dumps(dict(execute=cmd,arguments=args)).encode()+b'\n')
    while True:
        d=read()
        if 'error' in d:raise RuntimeError(d['error'])
        if 'return' in d:return d['return']
def hmp(command):
    v=qmp('human-monitor-command',**{'command-line':command})
    regs.write('> '+command+'\n'+v+'\n')
def snap(t):
    regs.write(f'--- {t:.3f} seconds ---\n')
    hmp('info registers')
    hmp('x/6i $pc')
    regs.flush()
with (D/'qmp.jsonl').open('wb') as log,(D/'monitor.log').open('w') as regs:
    p=sp.Popen(cmd,pass_fds=fds,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,bufsize=0)
    (D/'pid.txt').write_text(f'{p.pid}\n')
    thread=threading.Thread(target=drain,daemon=True)
    thread.start()
    try:
        read()
        qmp('qmp_capabilities')
        hmp('info mtree -f')
        hmp('info network')
        if bridge:
            bridge.peer.close()
            hmp('info usernet')
        hmp('info chardev')
        hmp('info qom-tree')
        snap(0)
        useirq=os.getenv('PULSE')=='1'
        if useirq:
            qs=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            qs.settimeout(2)
            qs.connect(str(R/'qtest.sock'))
            qf=qs.makefile('rb')
            with open(os.environ['QMEM'],'r+b') as f:
                tim=mmap.mmap(f.fileno(),4096,offset=0xf0c00000)
                irq=mmap.mmap(f.fileno(),4096,offset=0xe0200000)
            def pin(v):
                qs.sendall(f'set_irq_in /machine/unattached/device[0] unnamed-gpio-in 0 {v}\n'.encode())
                ans=qf.readline()
                if not ans.startswith(b'OK'):raise RuntimeError(ans)
            ntimer=0
            npulse=0
            nexttick=time.monotonic()+0.10
        start=time.monotonic()
        qmp('cont')
        times=[0.12,0.55,1.7,3.1]
        if useirq and os.getenv("LONG_RUN"):times.extend([6,12,20])
        if bridge:
            times=([0.12,0.55,3.1,6,11,16,22,30,36] if label=='network' else [0.12,0.55,3.1,6,8,10,12,16,22,30,36])
        for t in times:
            if not useirq:time.sleep(max(0,t+start-time.monotonic()))
            while useirq and time.monotonic()<t+start:
                if bridge:bridge.step(start)
                flags=struct.unpack_from('<I',irq,0x30)[0]
                if tim[8]&1==0:nexttick=time.monotonic()+0.010
                if time.monotonic()>nexttick and not flags:
                    flags=8
                    struct.pack_into('<I',irq,0x30,flags)
                    nexttick=time.monotonic()+0.010
                    ntimer+=1
                if flags:
                    pin(1)
                    time.sleep(0.00002)
                    pin(0)
                    npulse+=1
                time.sleep(0.00035)
            if useirq:regs.write(f'IRQ pulses={npulse} requested ticks={ntimer}\n')
            qmp('stop')
            snap(time.monotonic()-start)
            if t==times[-1] and useirq:
                import hashlib
                with open(os.environ['QMEM'],'rb') as mf:
                    for loc,filename in [(0xa7f00000,'rtt-arc.bin'),(0xa0033000,'rtthread.bin.1')]:
                        mf.seek(loc)
                        original=(R/filename).read_bytes()
                        readback=mf.read(len(original))
                        first=next((i for i,(x,y) in enumerate(zip(original,readback)) if x!=y),None)
                        if first is not None:regs.write('first difference at 0x%x\n'%(loc+first))
                        regs.write('readback 0x%x %s sha256=%s equal=%s\n'%(loc,filename,hashlib.sha256(readback).hexdigest(),original==readback))
                hmp('xp/12wx 0xa7f00000')
                hmp('xp/12wx 0xe0200000')
                hmp('xp/20wx 0xf0000040')
                hmp('xp/48wx 0xf0500000')
                hmp('xp/20wx 0xe0300390')
                hmp('xp/12wx 0xe0200030')
                hmp('xp/24wx 0xe0601000')
                hmp('xp/24wx 0xe0600000')
                hmp('xp/24wx 0xa0434000')
                hmp('xp/24wx 0xa04844a0')
                hmp('xp/4wx 0xa0286a88')
                hmp('xp/840wx 0xa02d3a68')
            if bridge and t in (6,8,10,11,12,16,22,30):
                hmp('info usernet')
                bridge.probe(t)
            if t==0.55 or (bridge and t in (16,30)):
                for addr in ['0','0xffff0000','0xa7f00000','0xe0200000']:
                    hmp('xp/12wx '+addr)
                hmp('x/8wx 0')
                hmp('x/8wx 0xffff0000')
                for addr in ['0xa0359000','0xa037a000','0xe03002c0','0xe0300390']:
                    hmp('xp/20wx '+addr)
                hmp('xp/840wx 0xa02d3a68')
                net=sp.run(['ss','-H','-lntup'],capture_output=True,text=True,timeout=6,check=True)
                (D/'ss.txt').write_text(''.join(s+'\n' for s in net.stdout.splitlines() if f'pid={p.pid},' in s))
                (D/'ss.err').write_text(net.stderr)
            qmp('cont')
        if bridge:
            bridge.finish()
            hmp('info usernet')
        qmp('quit')
        p.wait(timeout=4)
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=3)
            except sp.TimeoutExpired:p.kill();p.wait()
        thread.join(timeout=3)
        (D/'exit.txt').write_text(f'{p.returncode}\n')
        print(name,'pid',p.pid,'returncode',p.returncode)

