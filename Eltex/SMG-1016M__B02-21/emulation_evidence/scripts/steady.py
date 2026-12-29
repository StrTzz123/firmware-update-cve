#!/usr/bin/env python3
import os, subprocess as sp, sys, json, time, signal, shlex, socket, re, hashlib
from pathlib import Path
W,O,K=map(lambda k:Path(os.environ[k]),('W','O','K'))
guest='192.168.1.2'
def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
ports={80:free_port(),443:free_port()}
while len(set(ports.values()))<len(ports): ports[443]=free_port()
net='user,id=n0,restrict=on,net=192.168.1.0/24,host=192.168.1.1,dns=192.168.1.3'
for g,p in ports.items(): net+=f',hostfwd=tcp:127.0.0.1:{p}-{guest}:{g}'
args=['qemu-system-arm','-M','virt','-cpu','cortex-a15','-accel','tcg','-smp','2','-m','768M',
      '-nodefaults','-display','none','-monitor','none','-no-reboot',
      '-kernel',str(K/'vmlinuz-6.1.0-50-armmp'),'-initrd',str(W/'boot.cpio.gz'),
      '-append','console=ttyAMA0,115200 rdinit=/lab/init loglevel=7 panic=-1 net.ifnames=0',
      '-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:02:21:01',
      '-serial','file:'+str(O/'console.log'),'-device','virtio-serial-device,id=virtserial',
      '-chardev','file,id=obs,path='+str(O/'guest.log'),'-device','virtconsole,chardev=obs',
      '-pidfile',str(W/'vm.pid')]
print(shlex.join(args),flush=True)
(O/'ports.json').write_text(json.dumps({'guest':guest,'host_ip':'127.0.0.1','guest_to_host_tcp':ports},indent=2)+'\n')
def quit_signal(*a): raise SystemExit(128+a[0])
for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT): signal.signal(sig,quit_signal)
def log(name):
    f=O/name
    return f.read_bytes() if f.exists() else b''
def slices(x,a,b):
    return re.findall(b'--- '+a+b' ---\\r?\\n(.*?)--- '+b+b' ---',x,re.S)
def snapshot():
    x=log('guest.log') or log('console.log')
    nets=slices(x,b'NETSTAT',b'END NETSTAT')
    if nets: (O/'netstat.txt').write_bytes(nets[-1])
    ps=slices(x,b'PROCESSES',b'END PROCESSES')
    if ps: (O/'processes.txt').write_bytes(ps[-1])
    return nets
def host_ss():
    ss=sp.check_output(['ss','-ltnpH'])
    lines=[x for x in ss.splitlines(True) if f'pid={vm.pid},'.encode() in x]
    if lines: (O/'host-ss.txt').write_bytes(b''.join(lines))
    return b''.join(lines)
def probe(g,n,path="/"):
    port=ports[g]
    if vm.poll()!=None or f'127.0.0.1:{port} '.encode() not in host_ss():return
    proto='http' if g==80 else 'https'
    name=proto+'-'+str(n)+('-login' if path=='/login' else '')
    cmd=['curl','-q','--noproxy','*','--connect-timeout','3','--max-time','7','--http1.1',
         '--raw','-i','-sS','-H','Host: '+guest,'-H','Connection: close']
    if g==443:cmd+=['-k']
    cmd+=[f'{proto}://127.0.0.1:{port}{path}']
    c=sp.run(cmd,capture_output=True)
    print(name,c.returncode,len(c.stdout),c.stdout[:80],flush=True)
    (O/(name+'.raw')).write_bytes(c.stdout)
    (O/(name+'.stderr')).write_bytes(c.stderr)
    with (O/'probes.txt').open('ab') as out:
        out.write(('\n# '+time.strftime('%FT%T%z')+' '+name+'\n$ '+shlex.join(cmd)+'\n').encode())
        out.write(c.stdout+b'\n'+c.stderr+f'\n[curl exit={c.returncode}, bytes={len(c.stdout)}]\n'.encode())
    if path=='/' and f'Location: {proto}://{guest}/login'.encode() in c.stdout:
        probe(g,n,'/login')
start=time.monotonic()
vm=sp.Popen(args,stdin=sp.DEVNULL)
print('pid',vm.pid,flush=True)
try:
    n=0
    while vm.poll() is None and time.monotonic()-start < 225:
        time.sleep(1)
        nets=snapshot()
        elapsed=int(time.monotonic()-start)
        ready=nets and b'/webspp' in nets[-1]
        if (ready and n==0) or (n==1 and elapsed>=first+32) or (n==2 and elapsed>=first+85) or (n==0 and elapsed>=130):
            if n==0: first=elapsed
            n+=1
            print('elapsed',elapsed,'guest snapshots',len(nets),flush=True)
            for g in ports: probe(g,n)
        if n>=3: break
finally:
    if vm.poll() is None:
        print("Controlled shutdown after last probe or timeout",flush=True)
        vm.terminate()
        try:vm.wait(timeout=5)
        except sp.TimeoutExpired:vm.kill(); vm.wait()
    snapshot()
    print('QEMU exit',vm.returncode,'elapsed',round(time.monotonic()-start,2),flush=True)
