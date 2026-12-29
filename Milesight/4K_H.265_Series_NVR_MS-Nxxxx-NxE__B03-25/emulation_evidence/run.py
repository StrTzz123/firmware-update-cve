import argparse,os,time,socket,subprocess,sys,json,signal,shlex,datetime,re
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('name')
p.add_argument('--p2',action='store_true')
p.add_argument('--duration',type=int,default=80)
args=p.parse_args()
assert re.fullmatch(r'[A-Za-z0-9_-]+',args.name)
base=Path.cwd()
w=base/'_work'
o=base/'out'/args.name
o.mkdir(exist_ok=False)
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
http,https=port(),port()
assert http!=https
ip='192.168.5.200'
cmd=['qemu-system-aarch64','-name','B03-25-'+args.name,'-machine','virt,gic-version=3','-accel','tcg','-cpu','cortex-a72','-smp','4','-m','1536M','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','file:'+str(o/'console.log'),'-serial','file:'+str(o/'diagnostics.log'),'-pidfile',str(w/'virt.pid'),'-kernel',str(w/'Image.virt'),'-initrd',str(w/'guest.cpio'),'-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=7 panic=-1 printk.time=1']
for n in ('abcd' if args.p2 else 'abc'):
    cmd+=['-drive',f'if=none,id=nand{n},file={w}/nand-{n}.raw,format=raw,snapshot=on','-device',f'virtio-blk-pci,drive=nand{n}']
cmd+=['-netdev',f'user,id=lan,restrict=on,ipv6=off,net=192.168.5.0/24,dhcpstart={ip},hostfwd=tcp:127.0.0.1:{http}-{ip}:80,hostfwd=tcp:127.0.0.1:{https}-{ip}:443','-device','virtio-net-pci,netdev=lan,mac=52:54:00:03:25:01','-netdev','user,id=lan2,restrict=on,ipv6=off,net=192.168.10.0/24,dhcpstart=192.168.10.200','-device','virtio-net-pci,netdev=lan2,mac=52:54:00:03:25:02']
(o/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
def probe(scheme,path,key):
    sp=http if scheme=='http' else https
    c=['curl','-q','--noproxy','*','--http1.1','--silent','--show-error','--connect-timeout','3','--max-time','6','--include','--raw','--verbose','-H','Host: '+ip,'-H','Connection: close']
    if scheme=='https': c+=['--insecure']
    c+=[f'{scheme}://127.0.0.1:{sp}'+path]
    with (o/(key+'.txt')).open('wb') as f, (o/(key+'.trace')).open('wb') as e:
        r=subprocess.run(c,stdout=f,stderr=e)
    raw=(o/(key+'.txt')).read_bytes()
    entry=dict(time=now(),command=shlex.join(c),file=key+'.txt',exit=r.returncode,bytes=len(raw),status=raw[:120].split(b'\r')[0].decode('latin1'))
    data['probes'].append(entry)
    print(entry,flush=True)
    return raw.startswith(b'HTTP/')
def stop(*a):
    raise SystemExit(130)
for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
    signal.signal(sig,stop)
data=dict(start=now(),server='127.0.0.1',guest=ip,port_forwards={80:http,443:https},probes=[])
done=set()
with (o/'qemu.log').open('wb') as f:
    vm=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=f,stderr=f)
    try:
        data['pid']=vm.pid
        print(data,flush=True)
        (o/'result.json').write_text(json.dumps(data,indent=2)+'\n')
        start=time.monotonic()
        for delay in sorted(set([s for s in (12,25,44,65,90,120) if s<args.duration-3]+[args.duration-3])):
            while vm.poll() is None and time.monotonic()-start<delay:
                time.sleep(0.4)
            if vm.poll()!=None: break
            with (o/'forwarded.txt').open('a') as net:
                print(now(),file=net,flush=True)
                subprocess.run(['ss','-lntp',f'( sport = :{http} or sport = :{https} )'],stdout=net,stderr=net)
            buf=b''.join((o/s).read_bytes() for s in ('diagnostics.log','console.log') if (o/s).exists())
            for scheme,num in [('http',80),('https',443)]:
                if scheme in done: continue
                if num==443 and not re.search(rb':443\s+\S+\s+LISTEN',buf): continue
                if probe(scheme,'/',f'{delay}-{scheme}'):
                    done.add(scheme)
                    probe(scheme,'/html/index.html',f'{delay}-{scheme}-index')
            (o/'result.json').write_text(json.dumps(data,indent=2)+'\n')
        while vm.poll() is None and time.monotonic()-start<args.duration: time.sleep(0.4)
    finally:
        data['stopped_by_runner']=vm.poll() is None
        if vm.poll() is None:
            vm.terminate()
            try:vm.wait(timeout=6)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        data.update(end=now(),qemu_exit=vm.returncode)
        (o/'result.json').write_text(json.dumps(data,indent=2)+'\n')
        for src in ('diagnostics.log','console.log'):
            if (o/src).exists():
                raw=(o/src).read_bytes()
                pieces=re.findall(rb'>>> NETSTAT\r*\n(.*?)<<< NETSTAT',raw,re.S)
                if pieces:
                    (o/'netstat.txt').write_bytes(pieces[-1])
                    break
        print('QEMU exited',vm.returncode,flush=True)
