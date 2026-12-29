"""Launch exactly one isolated ARM VM, capture guest serial and the two local HTTP forwards."""
import os,sys,subprocess as sp,socket,signal,time,shlex,json,re,datetime
from pathlib import Path
mode, kernel, initrd, dest=sys.argv[1:]
d=Path(dest).resolve()
d.mkdir(exist_ok=True)
serial=d/'console.log'
ip='192.168.2.66'
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def fwdports():
    handles=[]
    try:
        for _ in range(2):
            s=socket.socket()
            s.bind(('127.0.0.1',0))
            handles.append(s)
        return dict(zip((80,443),[s.getsockname()[1] for s in handles]))
    finally:
        for s in handles: s.close()
ports=fwdports()
net='user,id=nic0,restrict=on,net=192.168.2.0/24,host=192.168.2.1,'+','.join(
    f'hostfwd=tcp:127.0.0.1:{h}-{ip}:{p}' for p,h in ports.items())
args=['qemu-system-arm','-name','B07-08-'+mode,'-no-user-config','-M','virt,highmem=off','-cpu','cortex-a15','-m','384','-accel','tcg',
      '-kernel',kernel,'-initrd',initrd,'-append','console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=7 panic=0 labmode='+mode,
      '-display','none','-monitor','none','-serial','file:'+str(serial),'-no-reboot','-netdev',net,'-device','virtio-net-device,netdev=nic0',
      '-pidfile',str(Path(initrd).parent/'vm.pid')]
(d/'qemu-command.txt').write_text(shlex.join(args)+'\n')
meta={'mode':mode,'start_utc':now(),'guest':ip,'host_ports':ports,'curl':[]}
def record():
    (d/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def state():
    return serial.read_bytes() if serial.exists() else b''
def hostss():
    cmd=['ss','-ltnp','(', 'sport','=',':'+str(ports[80]),'or','sport','=',':'+str(ports[443]),')']
    return sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT).stdout
def stop(*a): raise SystemExit(130)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT): signal.signal(sig,stop)
serial.write_bytes(b'')
with (d/'qemu.stderr.log').open('wb') as err, (d/'probes.txt').open('wb') as out:
    vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=err,stderr=err)
    try:
        meta['pid']=vm.pid
        record()
        end=time.monotonic()+100
        while vm.poll() is None and time.monotonic()<end:
            b=state()
            if b'== LAB READY ==' in b or b'Kernel panic' in b: break
            time.sleep(.5)
        meta['snapshot_complete']=b'== LAB READY ==' in state()
        ss=hostss()
        (d/'host-ss.txt').write_bytes(ss)
        for p,path in [(80,'/'),(443,'/'),(443,'/index.html'),(80,'/index.html')]:
            if vm.poll() is not None: break
            if b'Kernel panic' in state(): break
            port=ports[p]
            if not any((':'+str(port)+' ').encode() in line and ('pid='+str(vm.pid)+',').encode() in line for line in ss.splitlines()):
                out.write(f'Skipped {port}, no matching QEMU listener in ss.\n'.encode())
                continue
            proto='https' if p==443 else 'http'
            cmd=['curl','-q','--noproxy','*','-sS','-i','--http1.1','--connect-timeout','3','--max-time','6','-H','Host: '+ip,'-H','Connection: close']
            if p==443: cmd+=['-k']
            cmd+=[f'{proto}://127.0.0.1:{port}{path}']
            resp=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT)
            data=resp.stdout
            fn=f'curl-{p}-'+('root' if path=='/' else 'index')+'.raw'
            (d/fn).write_bytes(data)
            out.write(('\n$ '+shlex.join(cmd)+'\n').encode()+data+f'\n[curl exit {resp.returncode}]\n'.encode())
            meta['curl'].append(dict(file=fn,rc=resp.returncode,length=len(data),first=data.split(b'\n')[0][:160].decode(errors='replace').strip()))
            record()
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        meta.update(qemu_exit=vm.returncode,stop_utc=now())
        record()
        b=state()
        snaps=re.findall(rb'== LAB NET (\w+) ==\r?\n(.*?)== LAB ENDNET \1 ==',b,re.S)
        for key,chunk in snaps:
            (d/('netstat-'+key.decode()+'.txt')).write_bytes(chunk)
        if snaps: (d/'netstat.txt').write_bytes(snaps[-1][1])
        print(json.dumps(meta,indent=2))
