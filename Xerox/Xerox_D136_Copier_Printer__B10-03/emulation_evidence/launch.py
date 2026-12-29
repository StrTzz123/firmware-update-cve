#!/usr/bin/env python3
"""Serial QEMU runs. QMP via stdin/stdout only. Stop and reap the one owned child."""
from pathlib import Path
import sys, time, struct, os, shlex, json, subprocess, signal, resource, threading
root=Path('_work/rom')
out=Path('out')
case=sys.argv[1]
mode=sys.argv[2]
board=sys.argv[3]
seconds=float(sys.argv[4])
extra=sys.argv[5:]
dest=out/case
dest.mkdir(exist_ok=False)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
def elf(image,base=0x10000,entry=None):
    entry=base if entry is None else entry
    hdr=struct.pack('>16sHHIIIIIHHHHHH',b'\x7fELF\x01\x02\x01',2,20,1,entry,52,0,0,52,32,1,0,0,0)
    ph=struct.pack('>IIIIIIII',1,0x1000,base,base,len(image),len(image),7,0x1000)
    f=Path('_work')/(case+'.elf')
    f.write_bytes((hdr+ph).ljust(0x1000,b'\0')+image)
    return str(f)
args=['qemu-system-ppc','-name','B10-03-'+case,'-M',board,'-accel','tcg,thread=single','-m','256M','-smp','1','-nodefaults','-no-user-config','-no-reboot','-display','none','-monitor','none','-serial',f'file:{dest}/console.log','-serial',f'file:{dest}/serial1.log','-nic','none','-qmp','stdio','-S']
if mode in ('main','small'):
    args+=['-kernel',elf((root/f'vx-{mode}.raw').read_bytes())]
elif mode=='direct':
    args+=['-device',f'loader,file={root}/vx-main.raw,addr=0x10000,cpu-num=0,force-raw=on']
elif mode=='relocate':
    # Load at 64MiB+0x100. Move image down to 64KiB, replacing DTB only after boot.
    data=(root/'vx-main.raw').read_bytes()
    assert len(data)%4==0
    count=len(data)//4
    words=[0x3c800400,0x60840100,0x3ca00001,0x3cc00000+(count>>16),
           0x60c60000+(count&65535),0x7cc903a6,0x80e40000,0x90e50000,
           0x38840004,0x38a50004,0x4200fff0,0x7c0004ac,0x4c00012c,
           0x38600002,0x48010002]
    stub=struct.pack('>'+str(len(words))+'I',*words)
    args+=['-kernel',elf(stub.ljust(256,b'\0')+data,0x4000000)]
elif mode=='rom':
    args+=['-bios',str(root/'rom-fff00000.bin')]
else:
    raise ValueError(mode)
args+=['-d','in_asm,int,guest_errors,unimp','-D','/dev/stderr']+extra
(dest/'cmd.txt').write_text(shlex.join(args)+'\n')
print(shlex.join(args),flush=True)
# Keep first 2 MiB and last 8 KiB when exception loops are very verbose.
def drain(pipe):
    total=0;tail=b''; limit=2097152
    with (dest/'trace.log').open('wb') as trace:
        while True:
            data=pipe.read1(65536)
            if not data:break
            trace.write(data[:max(0,limit-total)])
            total+=len(data)
            if total>limit:tail=(tail+data)[-8192:]
        if total>limit:
            (dest/'trace-tail.log').write_bytes(tail[-(total-limit):])
        (dest/'trace.bytes').write_text(str(total)+'\n')
def on_signal(sig,frame):raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):signal.signal(sig,on_signal)
def run():
    start=time.monotonic()
    with (dest/'qmp.jsonl').open('w') as j, (dest/'monitor.txt').open('w') as mon:
        def recv():
            line=p.stdout.readline()
            if not line:raise EOFError
            j.write(line.decode());j.flush()
            return json.loads(line)
        def cmd(s,**kw):
            c={'execute':s}
            if kw:c['arguments']=kw
            p.stdin.write(json.dumps(c).encode()+b'\n');p.stdin.flush()
            while True:
                r=recv()
                if 'event' not in r:return r.get('return',r)
        def hmp(text):
            print('%.6f %s'%(time.monotonic()-start,text),file=mon)
            print(cmd('human-monitor-command',**{'command-line':text}),file=mon,flush=True)
        recv();cmd('qmp_capabilities')
        for t in ['info registers','info mtree','info tlb']:hmp(t)
        cmd('cont')
        t0=time.monotonic()
        for delay in [0.01,0.1,0.4,seconds]:
            if delay>seconds:continue
            time.sleep(max(0,delay+t0-time.monotonic()))
            cmd('stop')
            hmp('info registers')
            if delay<seconds:cmd('cont')
        hmp('info tlb')
        cmd('quit')
p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
(dest/'pid').write_text(str(p.pid)+'\n')
th=threading.Thread(target=drain,args=(p.stderr,));th.start()
try:
    try:run()
    except (EOFError,BrokenPipeError):print('QMP disconnected')
finally:
    try:p.wait(timeout=1)
    except subprocess.TimeoutExpired:
        p.terminate()
        try:p.wait(timeout=2)
        except subprocess.TimeoutExpired:p.kill();p.wait()
    th.join()
    (dest/'exit').write_text(str(p.returncode)+'\n')
    print('reaped',p.pid,'rc',p.returncode,'trace bytes',(dest/'trace.bytes').read_text().strip())
