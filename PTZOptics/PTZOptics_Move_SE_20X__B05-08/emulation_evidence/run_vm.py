"""Run one local-only ARM VM. Keep serial, in-guest and curl evidence apart."""
import json, time, os, subprocess as sp, socket, signal, shlex, sys, re, hashlib, datetime as dt
from pathlib import Path
W=Path(os.environ['W'])
O=Path(os.environ['O'])
tag=sys.argv[1]
assert tag in ('cold','web','full')
D=O/tag
D.mkdir(exist_ok=False)
def now():
    return dt.datetime.now().astimezone().isoformat()
def save():
    (D/'result.json').write_text(json.dumps(meta,indent=2)+'\n')
def exists():
    return [ln for ln in sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines() if 'B05-08' in ln]
if exists(): raise SystemExit('A B05-08 VM already exists')
ports={}
for g in [80,443]:
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        ports[g]=s.getsockname()[1]
ip='192.168.100.88'
net='user,id=n0,restrict=on,ipv6=off,net=192.168.100.0/24,host=192.168.100.1,dhcpstart='+ip
for g,h in ports.items(): net+=f',hostfwd=tcp:127.0.0.1:{h}-{ip}:{g}'
choices={ip:ports}
if tag=='web':
    other='192.168.100.89'
    choices[other]={}
    for g in (80,443):
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            h=s.getsockname()[1]
        choices[other][g]=h
        net+=f',hostfwd=tcp:127.0.0.1:{h}-{other}:{g}'
cmd=['qemu-system-arm' ,'-name','B05-08-'+tag,'-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-m','768','-smp',('1' if tag=='cold' else '4'),
     '-no-user-config','-nodefaults','-no-reboot','-monitor','none','-display','none','-serial','stdio',
     '-kernel',str(Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'),'-initrd',str(W/'system.cpio'),
     '-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=7 panic=-1',
     '-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:05:08:01']
(D/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
meta=dict(start=now(),guest=ip,port_forwards=ports,requests=[])
def select_address(data):
    global ip, ports
    if tag!='web': return
    match=re.findall(rb'(?:inet addr:|Setting IP address |get_local_ip: )(192[.]168[.]100[.]8[89])',data)
    if match:
        ip=match[-1].decode()
        ports=choices[ip]
        meta.update(guest=ip,port_forwards=ports,all_forwards=choices)
        save()
def probe(g,suffix,path='/'):
    proto='https' if g==443 else 'http'
    args=['curl','-q','--noproxy','*','-sv','--http1.1','--connect-timeout',('7' if tag=='web' else '3'),'--max-time',('12' if tag=='web' else '6'),'-i','-H','Host: '+ip,'-H','Connection: close']
    if g==443: args.append('-k')
    args+=[f'{proto}://127.0.0.1:{ports[g]}{path}']
    res=sp.run(args,capture_output=True)
    (D/(suffix+'.txt')).write_bytes(res.stdout)
    (D/(suffix+'.stderr')).write_bytes(res.stderr)
    header,_,body=res.stdout.partition(b'\r\n\r\n')
    row=dict(time=now(),file=suffix+'.txt',cmd=shlex.join(args),rc=res.returncode,status=header.split(b'\r\n')[0].decode('latin1'),bytes=len(res.stdout),body_bytes=len(body))
    if body:
        row['sha256_body']=hashlib.sha256(body).hexdigest()
        for name in ('protected.html','index.html','css/bootstrap.css'):
            f=W/'customer/www'/name
            if f.is_file() and f.read_bytes()==body: row['identical_to']='/customer/www/'+name
    meta['requests'].append(row)
    save()
    return header,body
def interrupt(sig,frame): raise SystemExit(128+sig)
for sig in [signal.SIGHUP,signal.SIGTERM]: signal.signal(sig,interrupt)
console=D/'console.log'
with console.open('wb') as log,(D/'qemu.stderr').open('wb') as err:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=err)
    try:
        start=time.monotonic()
        meta['pid']=vm.pid
        save()
        while vm.poll() is None and time.monotonic()-start<(88 if tag=='cold' else 130):
            data=console.read_bytes()
            if b'@@READY@@' in data or b'Kernel panic' in data: break
            if tag!='cold' and b'@@END-MID@@' in data and not meta['requests']:
                select_address(data)
                check=sp.run(['ss','-lntp','sport = :'+str(ports[80]),'or','sport = :'+str(ports[443])],capture_output=True)
                (D/'mid-ss.txt').write_bytes(check.stdout+check.stderr)
                if str(vm.pid).encode() in check.stdout and vm.poll() is None:
                    probe(80,'mid-http')
                    if vm.poll() is None: probe(443,'mid-https')
            time.sleep(.5)
        data=console.read_bytes().replace(b'\r',b'')
        meta['ready_marker']=b'@@READY@@' in data
        meta['observed_after_seconds']=round(time.monotonic()-start,2)
        for key in ['EARLY','MID','FINAL','DMESG']:
            marker=b'@@'+(b'' if key=='DMESG' else b'BEGIN-')+key.encode()+b'@@\n'
            part=data.partition(marker)[2].partition(b'@@END-'+key.encode()+b'@@')[0]
            if part:
                (D/(key.lower()+'.log')).write_bytes(part)
                if key in ('MID','FINAL') and b'-- netstat -lntup --' in part:
                    netstat=part.partition(b'-- netstat -lntup --\n')[2].partition(b'-- unix --')[0]
                    (D/(key.lower()+'-netstat.txt')).write_bytes(netstat)
                    (D/'netstat.txt').write_bytes(netstat)
        if vm.poll() is None and b'Kernel panic' not in data:
            select_address(data)
            checks=sp.run(['ss','-lntp','sport = :'+str(ports[80]),'or','sport = :'+str(ports[443])],capture_output=True)
            (D/'host-ss.txt').write_bytes(checks.stdout+checks.stderr)
            (D/'pgrep.txt').write_text('\n'.join(exists())+'\n')
            if str(vm.pid).encode() in checks.stdout and vm.poll() is None:
                hdr,body=probe(80,'probes')
                if b' 200 ' in hdr[:24] and b'css/bootstrap.css' in body: probe(80,'css','/css/bootstrap.css')
                if vm.poll() is None: probe(443,'https')
            else: meta['skipped']='no host socket confirmed for this pid'
        if vm.poll() is None: time.sleep(1)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        meta.update(end=now(),qemu_rc=vm.returncode,remaining=exists())
        save()
print((D/'result.json').read_text())
