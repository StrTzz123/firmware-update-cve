#!/usr/bin/env python3
import os,time,signal,subprocess as sp,shlex,select
from pathlib import Path
B=Path.home()/'lab_runs/B10-09'
O,W=Path(__file__).resolve().parent,B/'_work'
os.chdir(B)
def stop(*_): raise KeyboardInterrupt
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,stop)
for n in ['1','2']:
    path=O/('zimage'+n)
    path.mkdir(exist_ok=True)
    image=W/('part'+n)/'zImage'
    image.write_bytes((image.parent/'uImage').read_bytes()[64:])
    cmd=['qemu-system-arm','-name','B10-09-zimage'+n,'-M','vexpress-a15','-cpu','cortex-a15','-accel','tcg,thread=single','-m','512M','-smp','1','-nodefaults','-no-user-config','-display','none','-monitor','none','-audio','none','-nic','none','-serial','file:'+str(path/'console.log'),'-no-reboot','-kernel',str(image),'-append','console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1','-d','unimp,guest_errors']
    with (path/'qemu.log').open('wb') as log,(path/'run.txt').open('w') as info:
        print(shlex.join(cmd),file=info,flush=True)
        ts=time.monotonic()
        with sp.Popen(cmd,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.PIPE) as p:
            print('pid',p.pid,file=info,flush=True)
            try:
                while time.monotonic()-ts < 12 and log.tell()<65536:
                    if select.select([p.stderr],[],[],0.25)[0]:
                        data=os.read(p.stderr.fileno(),min(8192,65536-log.tell()))
                        if not data: break
                        log.write(data)
                    elif p.poll() is not None: break
                print('time limit 12s, diagnostic cap 65536 bytes; bytes before stop:',log.tell(),file=info)
            finally:
                if p.poll() is None: p.terminate()
                try: _,tail=p.communicate(timeout=3)
                except sp.TimeoutExpired: p.kill(); _,tail=p.communicate()
                log.write(tail[:65536-log.tell()])
                print('exit',p.returncode,'elapsed_s',round(time.monotonic()-ts,3),file=info)
    print(path,(path/'run.txt').read_text(),(path/'qemu.log').read_text(errors='replace')[:600],'serial bytes:',(path/'console.log').stat().st_size,flush=True)

