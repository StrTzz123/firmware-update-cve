#!/usr/bin/env python3
import os, time, signal, subprocess as sp, shlex
from pathlib import Path
B=Path.home()/'lab_runs/B10-09'
O=Path(__file__).resolve().parent
W=B/'_work'
os.chdir(B)
def stop(*_): raise KeyboardInterrupt
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,stop)
for n in ['1','2']:
    path=O/('native'+n)
    path.mkdir(exist_ok=True)
    cmd=['qemu-system-arm','-name','B10-09-native'+n,'-M','vexpress-a15','-cpu','cortex-a15','-accel','tcg,thread=single','-m','512M','-smp','1','-nodefaults','-no-user-config','-display','none','-monitor','none','-audio','none','-nic','none','-serial','file:'+str(path/'console.log'),'-no-reboot','-kernel',str(W/('part'+n)/'uImage'),'-append','console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1']
    with (path/'qemu.log').open('wb') as log,(path/'run.txt').open('w') as info:
        print(shlex.join(cmd),file=info,flush=True)
        ts=time.monotonic()
        with sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=log) as p:
            print('pid',p.pid,file=info,flush=True)
            try:
                p.wait(timeout=15)
            except sp.TimeoutExpired: print('timeout=15s',file=info)
            finally:
                if p.poll() is None:
                    p.terminate()
                    try: p.wait(4)
                    except sp.TimeoutExpired: p.kill(); p.wait()
                print('exit',p.returncode,'elapsed_s',round(time.monotonic()-ts,3),file=info)
    print(path,(path/'run.txt').read_text(),(path/'qemu.log').read_text(errors='replace')[:1600],'serial bytes:',(path/'console.log').stat().st_size if (path/'console.log').exists() else 'absent', flush=True)

