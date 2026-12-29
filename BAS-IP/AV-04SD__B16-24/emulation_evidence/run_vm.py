#!/usr/bin/env python3
"""Run a single, time-limited, isolated ARM guest. Only the child is signalled."""
import datetime,json,os,pathlib,re,select,shlex,signal,socket,subprocess,sys,time
from pathlib import Path
B=Path.cwd()
O=Path(os.environ.get('B16_OUT',B/'out'))
W=B/'_work'
K=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
def now():return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def abort(sig,frame):raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):signal.signal(sig,abort)
socks=[]
ports={}
for port in (80,81,443,8080):
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    ports[port]=s.getsockname()[1]
    socks.append(s)
net='user,id=net0,restrict=on,ipv6=off,net=10.0.2.0/24,host=10.0.2.2'
for gp,hp in ports.items():net+=f',hostfwd=tcp:127.0.0.1:{hp}-10.0.2.15:{gp}'
cmd=['qemu-system-arm','-machine','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-m','768','-smp','2','-nodefaults','-display','none','-monitor','none','-no-reboot','-serial','stdio','-kernel',str(K),'-initrd',str(W/'guest.cpio.gz'),'-append','console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7','-netdev',net,'-device','virtio-net-device,netdev=net0,mac=52:54:00:16:24:01','-device','virtio-rng-device']
(O/'qemu-command.txt').write_text(shlex.join(cmd)+'\n')
info={'start':now(),'guest_ip':'10.0.2.15','guest_to_loopback_tcp':ports,'probes':[]}
def save():
    (O/'vm.json').write_text(json.dumps(info,indent=2)+'\n')
def probe(tag,gp,path):
    url=f'{"https" if gp==443 else "http"}://127.0.0.1:{ports[gp]}{path}'
    name=tag+'-'+str(gp)+'-'+(path.strip('/').replace('/','_') or 'root')
    raw=O/(name+'.http')
    args=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','2','--max-time','6','-sS','-i','--raw','-H','Host: 192.168.0.1','-H','Connection: close',url]
    start=now()
    res=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    raw.write_bytes(res.stdout)
    (O/(name+'.stderr')).write_bytes(res.stderr)
    status=res.stdout.split(b'\r\n',1)[0][:180].decode('latin1')
    info['probes'].append(dict(time=start,stage=tag,url=url,guest_port=gp,rc=res.returncode,status=status,nbytes=len(res.stdout),file=raw.name))
    with (O/'probes.txt').open('ab') as t:
        t.write(f'\n--- {start} {tag} -> guest TCP {gp} ---\n$ {shlex.join(args)}\n'.encode())
        t.write(res.stdout+b'\n'+res.stderr+f'\n[curl exit={res.returncode}, stdout={len(res.stdout)} bytes]\n'.encode())
    print(tag,gp,path,status,res.returncode,flush=True)
    save()
    return status
def on_wait(tag,data):
    guest=data.split(('=== NETSTAT '+tag+' ===').encode())[-1].split(b'=== END NETSTAT')[0]
    with (O/'host-ss.txt').open('ab') as f:
        f.write(f'\n--- {now()} {tag} QEMU PID {p.pid} ---\n'.encode())
        result=subprocess.run(['ss','-ltnpH'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        for line in result.stdout.splitlines(True):
            if f'pid={p.pid},'.encode() in line:f.write(line)
    if tag=='panel':
        status=probe(tag,80,'/')
        if re.search(rb':443\s+',guest):probe(tag,443,'/')
        if re.search(rb':81\s+',guest):probe(tag,81,'/')
        if ' 200 ' in status:
            probe(tag,80,'/static/device.js')
            probe(tag,80,'/manifest.json')
    elif tag=='mini':
        gp=int(re.findall(rb'=== MINI PORT (\d+) ===',data)[-1])
        status=probe(tag,gp,'/')
        if ' 200 ' in status:
            for path in ('/banner.htm','/cgi-bin/menu.cgi','/cgi-bin/main.cgi'):probe(tag,gp,path)
        if re.search(rb':80\s+',guest):probe('recheck',80,'/')
    p.stdin.write(b'ok\n');p.stdin.flush()
for f in ['probes.txt','host-ss.txt']:(O/f).write_bytes(b'')
log=bytearray()
flags=set()
for s in socks:s.close()
start=time.monotonic()
with (O/'console.log').open('wb',buffering=0) as console,(O/'qemu.stderr').open('wb') as err:
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,start_new_session=True)
    try:
        info['pid']=p.pid
        print('started',p.pid,ports,flush=True)
        save()
        while True:
            if time.monotonic()-start>150:raise TimeoutError('guest deadline exceeded')
            if not select.select([p.stdout],[],[],1)[0]:continue
            chunk=os.read(p.stdout.fileno(),65536)
            if not chunk:break
            console.write(chunk)
            log.extend(chunk)
            if len(log)>12000000:raise RuntimeError('serial output cap reached')
            for tag in ('panel','mini'):
                if tag not in flags and f'=== WAIT {tag} ==='.encode() in log[-66000:]:
                    flags.add(tag)
                    on_wait(tag,bytes(log))
        p.wait(timeout=4)
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        info.update(end=now(),qemu_returncode=p.returncode,done_marker=b'=== DONE ===' in log,elapsed_seconds=round(time.monotonic()-start,2))
        save()
        for name,key in [('netstat','NETSTAT'),('sockets','SOCKETS')]:
            parts=re.findall(rb'(?ms)^=== '+key.encode()+rb' (\w+) ===.*?^=== END '+key.encode()+rb' \1 ===\r*\n',log)
            with (O/(name+'.txt')).open('wb') as f:
                for tag in parts:
                    begin=log.index(b'=== '+key.encode()+b' '+tag+b' ===')
                    end=log.index(b'\n',log.index(b'=== END '+key.encode()+b' '+tag+b' ===',begin))+1
                    f.write(log[begin:end])
        print('stopped',p.pid,info['qemu_returncode'],info['done_marker'],flush=True)
if not info['done_marker']:sys.exit(1)
