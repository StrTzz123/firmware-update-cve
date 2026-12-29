"""Bounded QEMU system emulation. No host devices. Optional isolated guest network. One child, always reaped."""
import os, sys, subprocess as sp, time, datetime, json, shlex, signal, threading
from pathlib import Path
O=Path(__file__).resolve().parent
W=O.parent/'_work'
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='milliseconds')
def interrupted(*args):
    raise KeyboardInterrupt
def run(tag, img, duration, preset=(), plugin=False):
    signal.signal(signal.SIGTERM,interrupted)
    signal.signal(signal.SIGHUP,interrupted)
    d=O/'trials'/tag
    d.mkdir(parents=True,exist_ok=True)
    base={'loader':0xf0800040,'main':0}[img]
    args=['qemu-system-arm','-name','B07-24-'+tag,'-M','none','-cpu','arm1176','-accel','tcg,thread=single','-m','4G','-nodefaults','-no-user-config','-display','none','-nic','none','-monitor','none','-serial','file:'+str(d/'serial.log'),'-qmp','stdio','-no-reboot','-S','-d','in_asm,int,guest_errors','-device',f'loader,file={W}/images/{img}.bin,force-raw=on,addr={base:#x},cpu-num=0']
    for a,b in preset:
        args+=['-device',f'loader,addr={a:#x},data={b:#x},data-len=4']
    model_irq='irq' in sys.argv
    if model_irq:
        args+=['-qtest','unix:'+str(W/'test.sock')+',server=on,wait=off','-qtest-log',str(d/'qtest.log')]
    net=None
    if 'slirp' in sys.argv:
        from nic import LocalNet
        net=LocalNet(d,cold='factory_net' in sys.argv)
        j=args.index('-nic')
        args[j:j+2]=net.args
    if 'window' in sys.argv:
        part=(W/'package'/'V1.25'/'1.25.brn').read_bytes()[24:]
        (W/'rom.bin').write_bytes(part.ljust(0x1000000,b'\xff'))
        args+=['-device',f'loader,file={W}/rom.bin,force-raw=on,addr=0xf8000000']
    if 'alias' in sys.argv:
        (W/'vectors.bin').write_bytes((W/'images'/'loader.bin').read_bytes()[:64])
        args+=['-device',f'loader,file={W}/vectors.bin,force-raw=on,addr=0']
    if plugin:
        args+=['-plugin',str(W/'board.so')]
    (d/'argv.txt').write_text(shlex.join(args)+'\n')
    def save_trace(pipe):
        cap=(24 if int(tag[:2])>=21 else 8)*1024*1024
        count=0
        with (d/'trace.log').open('wb') as f:
            while True:
                data=pipe.read1(65536)
                if not data:break
                f.write(data[:max(0,cap-count)])
                count+=len(data)
        (d/'trace.size').write_text(f'{count} bytes from stderr, up to {cap} kept\n')
    with (d/'monitor.txt').open('w',buffering=1) as log, (d/'qmp.jsonl').open('wb') as raw:
        p=sp.Popen(args,pass_fds=(net.fd,) if net else (),stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,cwd=d,env={**os.environ,'HOME':str(W/'home'),'FLASH_STATE':str(W/'state.bin') if 'nv' in sys.argv else ''})
        def record(msg):
            print(now(),msg,file=log)
        def recv():
            data=p.stdout.readline()
            if not data:raise RuntimeError('QEMU quit: '+str((d/'trace.log').read_bytes()[:300]))
            raw.write(data)
            return json.loads(data)
        def command(name,**kw):
            request=json.dumps({'execute':name,'arguments':kw}).encode()+b'\n'
            raw.write(request)
            p.stdin.write(request)
            p.stdin.flush()
            while True:
                r=recv()
                if 'event' not in r:break
            if 'error' in r:raise RuntimeError(r)
            return r['return']
        def hmp(s):
            record(s+'\n'+command('human-monitor-command',**{'command-line':s}))
        t=threading.Thread(target=save_trace,args=(p.stderr,),daemon=True)
        t.start()
        try:
            record(f'pid={p.pid} {tag} image={img} duration={duration}')
            record(recv())
            command('qmp_capabilities')
            for item in ['info mtree -f','info network','info registers','xp /16wx '+hex(base)]:hmp(item)
            if model_irq:
                from irq import IRQ
                irq=IRQ(W/'test.sock',d)
            if net:net.attach(irq)
            command('cont')
            start=time.monotonic()
            for secs in sorted(set(v for v in [0.025,0.15,0.5,1,2,4,8,15,25,35,45,55,65,75,85,duration] if v<=duration)):
                if model_irq:irq.until(start+secs)
                else:time.sleep(max(0,start+secs-time.monotonic()))
                hmp('info registers')
                if net and secs>=duration-15 and secs<duration:net.probe(p.pid)
            if net:
                if not net.curl:
                    net.probe(p.pid)
                    irq.until(time.monotonic()+9)
                net.run_poc(p.pid)
                if 'home' in sys.argv:
                    net.follow_home(p.pid)
                    if net.page:irq.until(time.monotonic()+9)
                net.finish()
                hmp('info usernet')
                for reg in [0xf0018000,0xf0019000,0xf000504c]:
                    hmp('xp /24wx '+hex(reg))
                for addr in [net.tx,net.rx]:
                    if addr:hmp('xp /24wx '+hex(addr))
            if model_irq:irq.close()
            command('stop')
            if 'tasks' in sys.argv:
                from threads import snapshot
                snapshot(command,d)
                if int(tag[:2])>=16:
                    hmp('xp /1bx 0x01a719bc')
                    hmp('xp /1wx 0xf004c60c')
            hmp('info registers')
            if model_irq or int(tag[:2])>=6:hmp('info qom-tree')
            if model_irq or int(tag[:2])>=6:hmp('xp /96wx 0x1ea1e90')
            else:hmp('x /8i $pc')
            hmp('info network')
            lines=sp.check_output(['ss','-H','-lntup']).splitlines(keepends=True)
            (d/'ss.txt').write_bytes(b''.join(x for x in lines if f'pid={p.pid},'.encode() in x))
            command('quit')
        finally:
            signal.signal(signal.SIGTERM,signal.SIG_IGN)
            try:p.wait(timeout=2)
            except sp.TimeoutExpired:
                p.terminate()
                try:p.wait(timeout=2)
                except sp.TimeoutExpired:p.kill();p.wait()
            t.join(2)
            record(f'reaped pid={p.pid} rc={p.returncode}')
            with (O/'timeline.txt').open('a') as f:print(now(),tag,img,p.pid,p.returncode,file=f)
        if p.returncode:raise SystemExit(1)
if __name__=='__main__':
    run(sys.argv[1],sys.argv[2],float(sys.argv[3]),[(int(a,0),int(b,0)) for a,b in (x.split('=') for x in sys.argv[4:] if '=' in x)],'plugin' in sys.argv)
