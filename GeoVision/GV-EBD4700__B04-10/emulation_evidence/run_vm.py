#!/usr/bin/env python3
from pathlib import Path
import sys,time,os,signal,shlex,subprocess as sp,socket,re,json,datetime
B=Path.home()/'lab_runs/B04-10'
W=B/'_work'
O=B/'out'
dest=O/sys.argv[1]
dest.mkdir(parents=True,exist_ok=True)
K=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def abort(*args):
    raise InterruptedError('interrupted')
signal.signal(signal.SIGTERM,abort)
signal.signal(signal.SIGHUP,abort)
serial=dest/'console.log'
serial.write_bytes(b'')
ip='192.168.0.13'
socks=[socket.socket() for _ in range(2)]
for s in socks: s.bind(('127.0.0.1',0))
ports={d:s.getsockname()[1] for d,s in zip((80,443),socks)}
net='user,id=n0,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.1,dhcpstart='+ip
net+=''.join(f',hostfwd=tcp:127.0.0.1:{p}-{ip}:{d}' for d,p in ports.items())
qemu=['/usr/bin/qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg',
      '-m','512M','-smp','2','-nodefaults','-no-reboot','-display','none','-monitor','none',
      '-serial','file:'+str(serial),'-kernel',str(K),'-initrd',str(W/'guest.cpio'),
      '-append','console=ttyAMA0,115200 rdinit=/lab/early panic=-1 loglevel=7',
      '-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:04:10:01']
(dest/'qemu.cmd').write_text(shlex.join(qemu)+'\n')
meta={'start_utc':now(),'guest':ip,'guest_to_localhost':ports,'curl':[]}
def check(p,tag):
    if p.poll() is not None: return
    with open(dest/'host-ss.txt','ab') as f:
        f.write(f'\n{now()} {tag} PID {p.pid}\n'.encode())
        f.flush()
        sp.run(['ss','-ltnp',f'( sport = :{ports[80]} or sport = :{ports[443]} )'],stdout=f,stderr=sp.STDOUT,timeout=5)
    with open(dest/'probes.txt','ab') as f:
        for d,proto in [(80,'http'),(443,'https')]:
            if p.poll() is not None: return
            cmd=['curl','-q','--noproxy','*','--http1.1','-isSv','--connect-timeout','2','--max-time','4',
                 '-H',f'Host: {ip}','-H','Connection: close']
            if d==443: cmd+=['-k']
            cmd+=[f'{proto}://127.0.0.1:{ports[d]}/']
            f.write(f'\n=== {now()} {tag} ===\n$ {shlex.join(cmd)}\n'.encode())
            f.flush()
            r=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE,timeout=7)
            (dest/f'{tag}-{proto}.stdout').write_bytes(r.stdout)
            (dest/f'{tag}-{proto}.stderr').write_bytes(r.stderr)
            f.write(r.stderr+r.stdout+f'\n[curl exit {r.returncode}]\n'.encode())
            meta['curl'].append(dict(tag=tag,scheme=proto,exit=r.returncode,stdout_bytes=len(r.stdout)))
for s in socks: s.close()
for name in ('host-ss.txt','probes.txt'): (dest/name).write_bytes(b'')
with open(dest/'qemu.log','wb') as log:
    p=sp.Popen(qemu,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    meta['pid']=p.pid
    t=time.monotonic()
    try:
        checked=False
        while p.poll() is None and time.monotonic()-t<65:
            data=serial.read_bytes()
            if not checked and b'=== B04 END mid ===' in data:
                check(p,'mid')
                checked=True
            if b'=== B04 READY ===' in data:
                check(p,'final')
                break
            time.sleep(0.4)
        if p.poll() is None and not meta['curl']: check(p,'timeout')
    finally:
        meta['stopped_by_runner']=p.poll() is None
        if p.poll() is None: p.terminate()
        try: p.wait(timeout=5)
        except sp.TimeoutExpired: p.kill();p.wait()
        meta.update(exit=p.returncode,stop_utc=now(),seconds=round(time.monotonic()-t,3))
        data=serial.read_bytes()
        meta['serial_bytes']=len(data)
        meta['observer_finished']=b'=== B04 READY ===' in data
        (dest/'netstat.txt').write_bytes(b''.join(re.findall(br'=== B04 NET .*?=== B04 END [^\n]*\n',data,re.S)))
        (dest/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(json.dumps(meta))
