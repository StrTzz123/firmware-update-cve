"""Serial capture, loopback-only forwards and GET / on the two local ports."""
from pathlib import Path
import subprocess as sp, socket, os, shlex, time, signal, sys, datetime, json, re
dest=Path('out')
prefix=sys.argv[1] if len(sys.argv)>1 else ''
def log(n): return dest/(prefix+n)
def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def stop(sig,frame): raise KeyboardInterrupt
for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
def choose(preferred):
    with socket.socket() as s:
        try: s.bind(('127.0.0.1',preferred))
        except OSError: s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
hp=choose(45105)
spn=choose(45106)
assert hp!=spn
fwd=f'user,model=cadence_gem,mac=52:54:00:05:05:05,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{hp}-10.0.2.15:80,hostfwd=tcp:127.0.0.1:{spn}-10.0.2.15:443'
cmd=['qemu-system-aarch64','-name','B05-05-observe','-M','xlnx-zcu102','-accel','tcg','-smp','4','-m','2048','-display','none','-audio','none','-monitor','none','-serial','stdio','-serial','file:'+str(log('guest.log')),'-no-reboot','-kernel','_work/Image','-dtb','_work/qemu.dtb','-drive','file=_work/sd.img,format=raw,if=sd,index=0,snapshot=on','-append','earlycon=cdns,mmio,0xff000000,115200n8 console=ttyPS0,115200 clk_ignore_unused cma=1150m strict-devmem=0 BOOTDEV=/dev/mmcblk0p1 ROOTDEV=/dev/mmcblk0p2 loglevel=7 panic=-1','-initrd','_work/observe.cpio','-nic',fwd]
log('guest.log').write_bytes(b'')
log('probes.txt').write_bytes(b'')
ss=['ss','-lntp',f'( sport = :{hp} or sport = :{spn} )']
summary={'started':now(),'port_forwards':{str(hp):80,str(spn):443},'guest':'10.0.2.15','probes':[]}
def save(): log('run.json').write_text(json.dumps(summary,indent=2)+'\n')
def probe(proto,port,count):
    opts=['-k'] if proto=='https' else []
    c=['curl','-q','--noproxy','*','--connect-timeout','3','--max-time','7','--http1.1','-sS','--raw','-i']+opts+[f'{proto}://127.0.0.1:{port}/']
    out=sp.run(c,stdout=sp.PIPE,stderr=sp.PIPE)
    base=f'{proto}-{count}'
    log(base+'.raw').write_bytes(out.stdout)
    log(base+'.stderr').write_bytes(out.stderr)
    with log('probes.txt').open('ab') as fp:
        fp.write(f'\n[{now()}] $ {shlex.join(c)}\n'.encode()+out.stdout+out.stderr+f'\n[curl exit {out.returncode}]\n'.encode())
    res={'time':now(),'protocol':proto,'curl_exit':out.returncode,'bytes':len(out.stdout),'raw':log(base+'.raw').name,'status':out.stdout.split(b'\r\n',1)[0][:100].decode('latin1')}
    summary['probes'].append(res)
    save()
    return out.stdout.startswith(b'HTTP/')
log('qemu.cmd').write_text(shlex.join(cmd)+'\n')
with log('console.log').open('wb') as con,log('qemu.log').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=con,stderr=err)
    t0=time.monotonic()
    summary['pid']=p.pid
    save()
    try:
        last=-100
        count=0
        first_ok=None
        while time.monotonic()-t0 < 155 and p.poll() is None:
            time.sleep(1)
            elapsed=time.monotonic()-t0
            if p.poll() is not None: break
            data=log('guest.log').read_bytes()
            if Path('_work/finish').exists(): break
            ready=b':80 ' in data and b'10.0.2.15/' in data
            if elapsed-last>=22 and (ready or elapsed>68):
                listeners=sp.check_output(ss)
                log('host-ss.txt').write_bytes(listeners)
                if listeners.count(f'pid={p.pid},'.encode())!=2: continue
                count+=1
                ok=probe('http',hp,count)
                secure=probe('https',spn,count)
                # On replay, repeat the two GETs originally issued in a second SSH session.
                if ok and os.getenv("B05_EXTRA_GET")=="1" and not log('get-root.raw').exists():
                    sp.run(['bash','out/get.sh',str(p.pid),str(hp)],check=False)
                last=time.monotonic()-t0
                if ok and secure and first_ok is None: first_ok=count
                if first_ok and count>first_ok and elapsed>70: break
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=8)
            except sp.TimeoutExpired: p.kill(); p.wait()
        summary.update(ended=now(),qemu_exit=p.returncode,elapsed_s=round(time.monotonic()-t0,2))
        save()
        log('host-ss-after.txt').write_bytes(sp.check_output(ss))
print(log('run.json').read_text())
