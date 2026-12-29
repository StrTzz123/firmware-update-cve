#!/usr/bin/env python3
"""Launch one PPC guest at a time. QMP is on pipes, serial on files, no host bridges."""
from pathlib import Path
import time, subprocess as sp, sys, os, signal, json, shlex, threading, re
work=Path('_work/ppc')
rom=work/'rom'
case,board,seconds,mem,mode,*extra=sys.argv[1:]
assert re.fullmatch(r'[a-zA-Z0-9-]+',case)
seconds=float(seconds)
dest=Path('out/ppc')/case
dest.mkdir()
def active():
    matches=sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout
    return [s for s in matches.splitlines() if 'B10-03' in s]
if active(): raise RuntimeError("Another B10-03 VM is active")
args=['qemu-system-ppc','-name','B10-03-'+case,'-M',board,'-accel','tcg,thread=single','-m',mem,'-smp','1','-nodefaults','-no-user-config','-no-reboot','-display','none','-monitor','none','-serial',f'file:{dest}/console.log','-serial',f'file:{dest}/serial1.log','-nic','none','-qmp','stdio','-S','-L',str(work/'qemu')]
if case=='observe-step':
    args[args.index('-accel')+1]+=',one-insn-per-tb=on'
network=case.endswith('-lan')
if network:
    import socket
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    (dest/'host_port').write_text(str(port)+'\n')
    ix=args.index('-nic')
    args[ix:ix+2]=['-netdev',f'user,id=isolated,restrict=on,ipv6=off,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80','-device','e1000-82544gc,netdev=isolated,mac=52:54:00:10:03:01,romfile=','-object',f'filter-dump,id=wire,netdev=isolated,maxlen=64,file={dest}/frames.pcap']
if mode in ['rom','altrom']:
    bios='rom-fff00000.bin' if mode=='rom' else 'rom-ffe80000.bin'
    args+=['-bios',str(rom/bios)]
elif mode=='flash':
    args+=['-drive',f'if=pflash,file={work}/mirror.bin,format=raw,snapshot=on']
elif mode=='default':
    pass
else:
    args+=['-kernel',str(work/(mode+'.elf'))]
args+=['-d','in_asm,int,guest_errors,unimp','-D','/dev/stderr']+extra
(dest/'cmd.txt').write_text(shlex.join(args)+'\n')
print(case,mode,board,mem,seconds,flush=True)
count=0
def drain(pipe):
    global count
    tail=b''; limit=2**21
    with (dest/'trace.log').open('wb') as trace:
        while True:
            data=pipe.read1(65536)
            if not data:break
            trace.write(data[:max(0,limit-count)])
            count+=len(data)
            if count>limit:tail=(tail+data)[-8192:]
        if count>limit:
            (dest/'trace-tail.log').write_bytes(tail[-(count-limit):])
        (dest/'trace.bytes').write_text(str(count)+'\n')
def on_signal(sig,frame):raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM,signal.SIGALRM):signal.signal(sig,on_signal)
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
        for t in ['info registers','info mtree','info tlb','info network']:hmp(t)
        if mode in ('flash','default'):
            hmp('xp /1wx 0x4fffffffc')
            hmp('xp /4wx 0x4fffff800')
        if mode.endswith(('shadow','board','sdram','pci')):
            hmp('xp /8wx 0x60000000')
            hmp('xp /1wx 0x5f4000e0')
        cmd('cont')
        t0=time.monotonic()
        logs=True
        for delay in sorted(set([.01,.1,.35,.7,1,2,4,8,15,25,40,60,90,120,seconds])):
            if delay>seconds:break
            while time.monotonic()-t0<delay:
                if count>1000000 and logs:
                    hmp('log none')
                    logs=False
                time.sleep(max(0,min(.025,delay+t0-time.monotonic())))
            cmd('stop')
            hmp('info registers')
            if case.startswith('observe') and delay in (8,seconds):
                for addr,size in [(0,0x10000),(0x33ffd04,0x0c002fc),(0xc000000,0x1000000),(0x1f000000,0x1000000),(0x60000000,0x200000)]:
                    name=work/f'{case}-{int(delay)}-{addr:x}.ram'
                    result=cmd('pmemsave',val=addr,size=size,filename=str(name))
                    if result:print(result,file=mon,flush=True)
            if delay<seconds:
                cmd('cont')
                if network and delay==15:
                    hmp('info network')
                    hmp('info usernet')
                    hmp('info pci')
                    ss=sp.run(['ss','-H','-lntp','sport','=',str(port)],capture_output=True,text=True)
                    (dest/'listening.txt').write_text(ss.stdout+ss.stderr)
                    if str(p.pid)+',' not in ss.stdout or f'127.0.0.1:{port}' not in ss.stdout:
                        raise RuntimeError('Loopback listener not verified for owned process')
                    curl=['curl','-q','--noproxy','*','-iv','--http1.1','--raw','--max-time','6','--connect-timeout','2','-H','Connection: close',f'http://127.0.0.1:{port}/']
                    (dest/'curl.cmd').write_text(shlex.join(curl)+'\n')
                    with (dest/'curl.stdout').open('wb') as body, (dest/'curl.stderr').open('wb') as err:
                        res=sp.run(curl,stdout=body,stderr=err,timeout=9,env=dict(os.environ,LC_ALL='C'))
                    (dest/'curl.exit').write_text(str(res.returncode)+'\n')
        hmp('info tlb')
        hmp('info network')
        hmp('info usernet')
        hmp('xp /8wx 0x10000')
        hmp('xp /8wx 0x00')
        if mode.endswith(('shadow','board','sdram','pci')):
            for off in ['0x5f4000e0','0x60000000','0x60000010','0x02c1b180','0x0340ffbc','0x03410e38','0x02d68e5c']:
                hmp('xp /4wx '+off)
            for off in (['0x2c1ac80','0x2c1b060','0x3bd0f94','0x170486c'] if mode.startswith('main') else ['0x2d6088','0x2d6470','0x33dcd8','0x14afac']):
                hmp('xp /8wx '+off)
        with (dest/'ss.txt').open('w') as fp:
            print('Host: ss -H -lntup restricted to QEMU pid %d'%p.pid,file=fp)
            ss=sp.run(['ss','-H','-lntup'],capture_output=True,text=True)
            print('exit',ss.returncode,file=fp)
            print(ss.stderr,end='',file=fp)
            fp.writelines(s for s in ss.stdout.splitlines(True) if f'pid={p.pid},' in s)
        cmd('quit')
p=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE)
(dest/'pid').write_text(str(p.pid)+'\n')
th=threading.Thread(target=drain,args=(p.stderr,));th.start()
try:
    signal.alarm(int(seconds)+25)
    try:run()
    except (EOFError,BrokenPipeError):print('QMP disconnected')
finally:
    signal.alarm(0)
    try:p.wait(timeout=1)
    except sp.TimeoutExpired:
        p.terminate()
        try:p.wait(timeout=2)
        except sp.TimeoutExpired:p.kill();p.wait()
    th.join()
    (dest/'exit').write_text(str(p.returncode)+'\n')
    print('reaped',p.pid,'rc',p.returncode,'trace bytes',count,'serial bytes',sum(x.stat().st_size for x in dest.glob('*[el1].log') if x.name in ['console.log','serial1.log']),flush=True)
    assert not active()
