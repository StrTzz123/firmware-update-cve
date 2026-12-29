"""Single QEMU instance. The serial observer is read-only. Stop only this Popen child."""
import os, pathlib, socket, signal, shlex, sys, subprocess, json, time
from probe import OUT, snapshot
tag=sys.argv[1]
assert tag in ('normal','post','storage','post-storage')
target=OUT/tag
target.mkdir(exist_ok=True)
work=pathlib.Path(os.environ.get('B10_BASE',str(OUT.parent)))/'_work'
image=work/(tag+'.cpio')
kernel=pathlib.Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
guest='192.168.1.179'
os.environ['GUEST_IP']=guest
sockets=[socket.socket() for _ in range(3)]
for sock in sockets:
    sock.bind(('127.0.0.1',0))
fw={p:s.getsockname()[1] for p,s in zip([80,443,8080],sockets)}
net='user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1'
for gp,hp in fw.items():
    net+=f',hostfwd=tcp:127.0.0.1:{hp}-{guest}:{gp}'
cmd=['/usr/bin/qemu-system-arm','-name','B10-17-'+tag,'-no-user-config','-nodefaults','-display','none',
     '-monitor','none','-serial','stdio','-no-reboot','-accel','tcg','-M','virt,highmem=off','-cpu','cortex-a15',
     '-m','512M','-smp','1','-kernel',str(kernel),'-initrd',str(image),
     '-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/lab-init panic=-1',
     '-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:10:17:01']
(target/'qemu.argv').write_text(shlex.join(cmd)+'\n')
def stop(*_): raise SystemExit(128)
for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
for s in sockets: s.close()
log=target/'console.log'
start=time.monotonic()
meta={'tag':tag,'guest':guest,'forwards':fw}
with log.open('wb') as serial,(target/'qemu.log').open('wb') as err:
    p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=serial,stderr=err)
    meta['pid']=p.pid
    try:
        deadline=start+100
        while p.poll() is None and time.monotonic()<deadline:
            data=log.read_bytes()
            if b'Kernel panic' in data: break
            if b'=== END SAMPLE 3 ===' in data:
                snapshot(tag,fw,pid=p.pid)
                meta['probe_s']=round(time.monotonic()-start,2)
                break
            time.sleep(.5)
    finally:
        if p.poll() is None:
            meta['stopped_by_runner']=True
            p.terminate()
            try: p.wait(8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        meta.update(exit=p.returncode,elapsed_s=round(time.monotonic()-start,2))
        (target/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(meta)
data=log.read_bytes()
for key,a,b in [('netstat','NETSTAT','MOUNTS'),('ps','PS','IFCONFIG'),('ifconfig','IFCONFIG','NETSTAT'),('mounts','MOUNTS','END SAMPLE 3')]:
    sample=data.split(b'=== SAMPLE 3 ===')[-1].split(b'=== END SAMPLE 3 ===')[0]
    x=('=== '+a+' ===').encode()
    y=('=== '+b+' ===').encode()
    if x in sample:
        (target/(key+'.txt')).write_bytes(sample.split(x)[1].split(y)[0].lstrip(b'\r\n'))
