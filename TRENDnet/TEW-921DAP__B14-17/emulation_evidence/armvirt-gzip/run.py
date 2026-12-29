#!/usr/bin/env python3
"""One foreground guest with a bounded lifetime, read-only Web checks on loopback."""
import datetime, json, os, shlex, signal, socket, subprocess as sp, sys, time, re
from pathlib import Path
work,out,k=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
out.mkdir(exist_ok=True)
def stamp(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def interrupt(*_): raise KeyboardInterrupt
for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM): signal.signal(sig,interrupt)
socks=[socket.socket() for i in range(2)]
for s in socks: s.bind(('127.0.0.1',0))
ports={g:s.getsockname()[1] for g,s in zip((80,443),socks)}
ip='192.168.10.100'
net='user,id=n0,restrict=on,ipv6=off,net=192.168.10.0/24,host=192.168.10.2,dhcpstart='+ip
for guest,host in ports.items(): net+=f',hostfwd=tcp:127.0.0.1:{host}-{ip}:{guest}'
serial=out/'console.log'
observer=out/'guest.log'
cmd=['qemu-system-aarch64','-machine','virt','-cpu','cortex-a57','-accel','tcg',
     '-m','768M','-smp','2','-display','none','-monitor','none','-no-reboot','-nodefaults',
     '-serial','file:'+str(serial),'-chardev','file,id=log,path='+str(observer),
     '-device','virtio-serial-device','-device','virtserialport,chardev=log,name=lab.log',
     '-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:14:17:01',
     '-device','virtio-rng-device','-kernel',str(work/k),
     '-initrd',str(work/'initrd.gz'),'-append','console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/lab/early.sh loglevel=7 panic=5']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
meta={'start':stamp(),'guest_ip':ip,'guest_to_host_localhost':ports,'checks':[]}
def save(): (out/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def readlog(file): return file.read_bytes() if file.is_file() else b''
def collect():
    data=readlog(observer) or readlog(serial).replace(b'\r',b'')
    for key,content in re.findall(rb'@@NET (\w+)\n(.*?)@@END \1\n',data,re.S):
        name=key.decode()
        (out/('netstat.'+name+'.txt')).write_bytes(content)
        (out/'netstat.txt').write_bytes(content)
    for key,nextkey,filename in [(b'@@LOGREAD',b'@@DMESG','logread.log'),(b'@@DMESG',b'@@COLLECTED','dmesg.log')]:
        if key in data and nextkey in data:
            (out/filename).write_bytes(data.split(key+b'\n',1)[1].split(nextkey,1)[0])
    return data
def check(proto,path,label):
    guest=80 if proto=='http' else 443
    url=f'{proto}://127.0.0.1:{ports[guest]}{path}'
    curl=['curl','-q','--noproxy','*','-sS','--http1.1','--connect-timeout','3','--max-time','8',
          '--raw','-i','-H','Host: '+ip,'-H','Connection: close']
    if proto=='https': curl+=['-k']
    curl.append(url)
    cp=sp.run(curl,capture_output=True)
    (out/(label+'.http')).write_bytes(cp.stdout)
    (out/(label+'.stderr')).write_bytes(cp.stderr)
    with (out/'probes.txt').open('ab') as f:
        f.write(('$ '+shlex.join(curl)+'\n').encode()+cp.stdout+b'\n'+cp.stderr+f'\n[exit={cp.returncode}]\n'.encode())
    check={'at':stamp(),'label':label,'command':shlex.join(curl),'exit':cp.returncode,'bytes':len(cp.stdout),
           'status':cp.stdout.split(b'\r\n',1)[0][:128].decode('latin1'),'error':cp.stderr.decode(errors='replace')}
    meta['checks'].append(check); save()
    return cp.stdout
for s in socks: s.close()
t0=time.monotonic()
with (out/'qemu.log').open('wb') as log:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    try:
        meta['pid']=p.pid; save()
        while p.poll() is None and time.monotonic()-t0<205:
            data=collect()
            if b'@@END measured' in data: break
            time.sleep(1)
        meta['last_stage_seconds']=round(time.monotonic()-t0,1)
        if p.poll() is None:
            resp=check('http','/','http-root')
            tls=check('https','/','https-root')
            if b'200 OK' in resp[:48] or b'200 OK' in tls[:48]:
                check('http' if b'200 OK' in resp[:48] else 'https','/main.html','main')
                if b'200 OK' in resp[:48] and b'200 OK' in tls[:48]: check('https','/main.html','main-tls')
        while p.poll() is None and time.monotonic()-t0<230 and b'@@FINISHED' not in collect():
                time.sleep(1)
    finally:
        if p.poll() is None:
            meta['stop']='SIGTERM sent to own QEMU only'
            p.terminate()
            try: p.wait(8)
            except sp.TimeoutExpired:
                p.kill(); p.wait(); meta['stop']='SIGKILL after 8 s'
        else: meta['stop']='QEMU exited'
        collect()
        meta.update(end=stamp(),returncode=p.returncode,elapsed_s=round(time.monotonic()-t0,1)); save()
        print(json.dumps(meta,indent=2))
