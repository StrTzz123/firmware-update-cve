#!/usr/bin/env python3
from pathlib import Path
import os,sys,time,signal,subprocess as sp,socket,shlex,datetime,shutil,json
B=Path.home()/'lab_runs/B10-09'
W,O=B/'_work',Path(__file__).resolve().parent
K=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
os.chdir(B)
def stop(*_): raise KeyboardInterrupt
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,stop)
def run(n):
    d=O/('virt'+n)
    d.mkdir(exist_ok=True)
    log=d/'console.log'
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    cmd=['qemu-system-arm','-name','B10-09-virt'+n,'-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg,thread=single','-smp','1','-m','512M','-nodefaults','-no-user-config','-display','none','-monitor','none','-serial','file:'+str(log),'-no-reboot','-kernel',str(K),'-initrd',str(W/('guest'+n+'.cpio')),'-append','console=ttyAMA0,115200 rdinit=/lab/early panic=-1 loglevel=7','-netdev',f'user,id=nic0,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80','-device','virtio-net-device,netdev=nic0','-device','virtio-rng-device']
    ts=time.monotonic()
    info={'guest':n,'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'kernel':str(K),'host_port':port,'guest_port':80,'cmd':shlex.join(cmd)}
    def save():
        (d/'run.json').write_text(json.dumps(info,indent=2)+'\n')
    def waitmark(mark,timeout):
        end=time.monotonic()+timeout
        while time.monotonic()<end and p.poll() is None:
            if log.exists() and mark in log.read_bytes(): return True
            time.sleep(.25)
        return False
    save()
    with (d/'qemu.log').open('wb') as stderr, sp.Popen(cmd,stdin=sp.DEVNULL,stdout=stderr,stderr=stderr) as p:
        info['pid']=p.pid
        save()
        print('starting',n,p.pid,port,flush=True)
        try:
            info['snapshot']=waitmark(b'=== END_NETSTAT ===',50)
            if p.poll() is None:
                sort=['ss','-ltnp','sport', '=', ':'+str(port)]
                ss=sp.run(sort,capture_output=True)
                (d/'ss-host.txt').write_bytes(ss.stdout+ss.stderr)
                if (b'pid='+str(p.pid).encode()+b',') in ss.stdout:
                    curl=['curl','-q','--noproxy','*','-i','-v','--http1.1','--connect-timeout','3','--max-time','7','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                    info['curl']=shlex.join(curl)
                    with (d/'probes.txt').open('wb') as h:
                        info['curl_exit']=sp.run(curl,stdout=h,stderr=sp.STDOUT).returncode
                else: info['probe_skipped']='no matching PID in ss'
                save()
                if info['snapshot']: info['final']=waitmark(b'=== DONE_B10_09 ===',28)
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(5)
                except sp.TimeoutExpired: p.kill(); p.wait()
                info['stopped_by_runner']=True
            info.update(exit=p.returncode,elapsed_s=round(time.monotonic()-ts,3))
            save()
    raw=log.read_bytes() if log.exists() else b''
    begin=b'=== BEGIN_NETSTAT ==='
    end=b'=== END_NETSTAT ==='
    if begin in raw and end in raw:
        (d/'netstat.txt').write_bytes(raw.split(begin,1)[1].split(end,1)[0])
    print(info,flush=True)
    print(raw[-2600:].decode('utf-8','replace'),flush=True)
if __name__=='__main__':
    for n in sys.argv[1:] or ['1','2']:
        assert n in ('1','2')
        run(n)

