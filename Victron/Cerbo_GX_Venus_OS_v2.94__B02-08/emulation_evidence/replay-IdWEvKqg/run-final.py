#!/usr/bin/env python3
"""One isolated VM at a time. All files are under LAB, and curl uses only the local forward."""
import os, sys, shlex, time, socket, json, signal, subprocess as sp
from pathlib import Path
from datetime import datetime
W, O = Path(os.environ['W']), Path(os.environ['O'])
K = Path.home()/'datasets/kernels/arm_virt'
D = O/'native'
D.mkdir(exist_ok=True)
def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
fwd=f'hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80'
net=f'user,id=eth,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,{fwd}'
kernel=W/'rootfs/boot/zImage-5.10.109-venus-8'
cmd=['qemu-system-arm','-M','orangepi-pc','-m','1024M','-accel','tcg,thread=single',
     '-display','none','-monitor','none','-serial','stdio','-serial','file:'+str(D/'guest.log'),
     '-no-reboot','-pidfile',str(W/'vm.pid'),'-kernel',str(kernel),'-dtb',str(W/'h3.dtb'),
     '-drive',f'file={W}/card.img,format=raw,if=sd,snapshot=on',
     '-append','console=ttyS0,115200 earlycon=uart8250,mmio32,0x01c28000 root=/dev/mmcblk1p2 ro rootwait rootfstype=ext4 loglevel=7 maxcpus=1 panic=-1',
     '-nic',net.replace('id=eth,','')+',mac=52:54:00:02:08:15']
(D/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
summary={'start':stamp(),'host_port':port,'forward':fwd,'requests':[]}
def log(s):
    print(stamp(),s,flush=True)
def read(p):
    return p.read_bytes() if p.exists() else b''
def capture(path, tag):
    url=f'http://127.0.0.1:{port}'+path
    args=['curl','-q','--noproxy','*','--http1.1','--raw','-i','-sS','--connect-timeout','3',
          '--max-time','12','-H','Connection: close',url]
    started=stamp()
    proc=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE,timeout=16)
    raw=proc.stdout
    (D/(tag+'.http')).write_bytes(raw)
    (D/(tag+'.stderr')).write_bytes(proc.stderr)
    with (D/'probes.txt').open('ab') as f:
        f.write((f'[{started}] $ {shlex.join(args)}\n').encode())
        f.write(raw)
        f.write(b'\n'+proc.stderr+f'\n[curl rc={proc.returncode}, stdout bytes={len(raw)}]\n\n'.encode())
    status=raw.split(b'\r\n',1)[0][:100].decode('latin1')
    summary['requests'].append(dict(time=started,path=path,rc=proc.returncode,status=status,bytes=len(raw),file=tag+'.http'))
    log((path,proc.returncode,status,len(raw)))
    return status.startswith('HTTP/') and proc.returncode==0
def stop(sig,frame):
    raise SystemExit(128+sig)
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGHUP,stop)
for name in ['probes.txt','guest.log','netstat.txt','ss-host.txt']:
    (D/name).write_bytes(b'')
t0=time.monotonic()
with (D/'console.log').open('wb') as console, (D/'qemu.stderr').open('wb') as err:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=console,stderr=err)
    log(('pid',vm.pid,fwd))
    summary['pid']=vm.pid
    ok=False
    try:
        n=0
        retry=0
        while vm.poll() is None and time.monotonic()-t0<235:
            time.sleep(1)
            guest=read(D/'guest.log') or read(D/'console.log')
            if b'Kernel panic' in read(D/'console.log'):
                log('kernel panic')
                break
            seconds=round(time.monotonic()-t0,1)
            if seconds>=65 and b'INIT: version' not in read(D/'console.log'):
                log('did not reach init in 65s')
                break
            if not ok and seconds>=retry and (b':80 ' in guest or b'hiawatha.' in guest or seconds>=64):
                n+=1
                with (D/'ss-host.txt').open('ab') as fp:
                    sp.run(['ss','-ltnp','sport','=',f':{port}'],stdout=fp,stderr=fp)
                ok=capture('/',f'root-{n}')
                retry=seconds+12
                if ok:
                    capture('/app/','app')
            if ok and b'LAB: /data/rc.local reached' in read(D/'console.log') and b'=== END SOCKET OWNERS ===' in guest and b'tcp 80 ' in guest and b'=== END SAMPLE 5 ===' in guest:
                time.sleep(5)
                capture('/','root-final')
                break
            if b'=== END SAMPLE 12 ===' in guest and seconds>=185:
                break
    finally:
        if vm.poll() is None:
            log('terminating own VM')
            vm.terminate()
            try: vm.wait(timeout=8)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        log(('vm exit',vm.returncode))
        summary.update(end=stamp(),qemu_exit=vm.returncode,seconds=round(time.monotonic()-t0,1))
        (D/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
        guest=read(D/'guest.log') or read(D/'console.log')
        segments=guest.split(b'=== NETSTAT ===')[1:]
        full=[s.split(b'=== END NETSTAT ===')[0].lstrip(b'\r\n') for s in segments if b'=== END NETSTAT ===' in s]
        if full: (D/'netstat.txt').write_bytes(full[-1])
        with (D/'ss-after.txt').open('wb') as fp:
            sp.run(['ss','-ltnp','sport','=',f':{port}'],stdout=fp,stderr=fp)
