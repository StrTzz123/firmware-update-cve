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
        end=time.monotonic()+(20 if mode in ("native","zimage") else 110)
        while vm.poll() is None and time.monotonic()<end:
            b=state()
            if b'== LAB READY ==' in b or b'Kernel panic' in b: break
            time.sleep(.5)
        meta['snapshot_complete']=b'== LAB READY ==' in state()
        ss=hostss()
        (d/'host-ss.txt').write_bytes(ss)
        paths=[(80,'/'),(443,'/'),(443,'/index.html'),(80,'/index.html')]
        asset_paths=['/styles/bootstrap.min.css','/styles/ui_style.css','/ptmp-master.js']
        for p,path in paths:
            if path in asset_paths and path[1:].encode() not in index_body: continue
            if vm.poll() is not None or not meta["snapshot_complete"]: break
            if b'Kernel panic' in state(): break
            port=ports[p]
            if not any((':'+str(port)+' ').encode() in line and ('pid='+str(vm.pid)+',').encode() in line for line in ss.splitlines()):
                out.write(f'Skipped {port}, no matching QEMU listener in ss.\n'.encode())
                continue
            proto='https' if p==443 else 'http'
            cmd=['curl','-q','--noproxy','*','-sS','-i','--http1.1','--connect-timeout','3','--max-time','6','-H','Host: '+ip,'-H','Connection: close']
            if p==443 and mode=='baseline': cmd+=['-k']
            cmd+=[f'{proto}://127.0.0.1:{port}{path}']
            resp=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT)
            data=resp.stdout
            fn=f'curl-{p}-'+('root' if path=='/' else 'index')+'.raw'
            if path in asset_paths:
                fn='curl-80-'+path.rsplit('/',1)[1]+'.raw'
            elif '?' in path:
                fn='curl-80-redirect.raw'
            if mode=='web' and p==80 and path=='/':
                target=re.search(rb'(?im)^Location: /?(index\.html\?h=[0-9a-f]+)\r?$',data.partition(b'\r\n\r\n')[0])
                if target: paths.append((80,'/'+target.group(1).decode()))
            if mode=='web' and p==80 and path=='/index.html' and data.startswith(b'HTTP/1.1 200 '):
                index_body=data.partition(b'\r\n\r\n')[2]
                paths.extend((80,a) for a in asset_paths)
            (d/fn).write_bytes(data)
            if path in asset_paths:
                shown=data.partition(b'\r\n\r\n')[0]+b'\r\n\r\n[raw file: '+fn.encode()+b']'
            else: shown=data
            out.write(('\n$ '+shlex.join(cmd)+'\n').encode()+shown+f'\n[curl exit {resp.returncode}]\n'.encode())
            meta['curl'].append(dict(file=fn,path=path,port=p,rc=resp.returncode,length=len(data),first=data.split(b'\n')[0][:160].decode(errors='replace').strip()))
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
