"""Run one firmware userspace boot and observe only its loopback HTTP forward."""
import sys,os,subprocess as sp,time,json,shlex,socket,hashlib,signal
from pathlib import Path
O=Path(os.environ['O']);W=Path(os.environ['W']);K=Path(os.environ['K'])
stage=sys.argv[1]
assert stage in ('stock','adapted')
stock=stage=='stock'
d=O/'stock' if stock else O
d.mkdir(exist_ok=True)
console=d/'console.log'
port=None
cmd=['qemu-system-arm','-name','B10-08-'+stage,'-M','virt,highmem=off','-cpu','cortex-a15','-m','512M','-smp','1','-accel','tcg,thread=single','-nodefaults','-no-user-config','-display','none','-monitor','none','-serial','file:'+str(console),'-no-reboot','-kernel',str(K/'vmlinuz-6.1.0-50-armmp'),'-initrd',str(W/(stage+'.cpio')),'-append','console=ttyAMA0,115200 rdinit=/lab/early panic=-1 loglevel=7']
net='user,id=nic0,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.1,dhcpstart=192.168.0.35'
if not stock:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    net+=f',hostfwd=tcp:127.0.0.1:{port}-192.168.0.35:80'
cmd+=['-netdev',net,'-device','virtio-net-device,netdev=nic0,mac=00:40:d0:13:c3:48','-device','virtio-rng-device']
(d/'qemu.argv').write_text(shlex.join(cmd)+'\n')
def stop(*_):
    raise KeyboardInterrupt()
signal.signal(signal.SIGTERM,stop); signal.signal(signal.SIGHUP,stop)
def runprobes():
    results=[]
    stamp=time.strftime('%FT%T%z')
    (d/'host-ss.txt').write_bytes(sp.check_output(['ss','-ltnp','sport','=',':'+str(port)]))
    with (d/'probes.txt').open('wb') as allraw,(d/'curl.trace').open('wb') as trace:
        for path in ['/','/home.htm','/login.htm','/tool_firmware.htm','/firmware_upgrade.htm']:
            tag=path[1:] or 'index.html'
            call=['curl','-q','--noproxy','*','-sSv','--include','--raw','--connect-timeout','3','--max-time','6',f'http://127.0.0.1:{port}'+path]
            r=sp.run(call,stdout=sp.PIPE,stderr=sp.PIPE)
            raw=r.stdout
            headers,_,body=raw.partition(b'\r\n\r\n')
            status=headers.split(b'\r\n')[0].decode('latin1')
            (d/(tag+'.http')).write_bytes(raw)
            trace.write((shlex.join(call)+'\n').encode()+r.stderr)
            allraw.write(raw)
            target=W/'rootfs/var/www'/tag
            results.append(dict(path=path,curl_rc=r.returncode,status=status,response_bytes=len(raw),body_bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),same_as_firmware=(target.read_bytes()==body)))
    return dict(timestamp=stamp,host='127.0.0.1',host_port=port,guest='192.168.0.35',guest_port=80,results=results)
with (d/'qemu.stderr').open('wb') as err:
    start=time.monotonic()
    info=dict(stage=stage,started=time.strftime('%FT%T%z'),host_port=port)
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=err)
    info['pid']=p.pid
    (d/'vm.pid.txt').write_text(str(p.pid)+'\n')
    print('QEMU',p.pid,port,flush=True)
    try:
        while p.poll() is None and time.monotonic()-start < (45 if stock else 130):
            time.sleep(.5)
            data=console.read_bytes() if console.exists() else b''
            if b'Kernel panic' in data:
                info['reason']='panic';time.sleep(1);break
            if not stock and b'[lab] snapshot-2-end' in data and 'http' not in info:
                info['http']=runprobes()
                print(info['http'],flush=True)
            if b'[lab] observations complete' in data:
                info['reason']='observed';break
        if 'reason' not in info:
            info['reason']='exited' if p.poll()!=None else 'timeout'
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=5)
            except sp.TimeoutExpired: p.kill();p.wait()
        info.update(exit_code=p.returncode,ended=time.strftime('%FT%T%z'),elapsed_s=round(time.monotonic()-start,2))
        (d/'run.json').write_text(json.dumps(info,indent=2)+'\n')
if console.exists():
    raw=console.read_bytes()
    for key in ['netstat','ifconfig','ps','messages','mounts','sockets','net/tcp','net/udp','net/tcp6','net/udp6']:
        parts=raw.split(('---BEGIN '+key+'---\r\n').encode())
        for i,b in enumerate(parts[1:],1):
            block,sep,_=b.partition(('\r\n---END '+key+'---').encode())
            if sep:
                name=key.replace('/','-')
                (d/(name+'.txt')).write_bytes(block)
                if not stock: (d/(name+'.'+str(i)+'.txt')).write_bytes(block)
if info.get('reason')!='observed': sys.exit(1)
