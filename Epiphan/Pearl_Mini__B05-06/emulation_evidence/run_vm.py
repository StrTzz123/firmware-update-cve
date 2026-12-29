#!/usr/bin/env python3
"""One isolated QEMU process. No forwarding outside IPv4 loopback."""
import datetime,os,shlex,signal,socket,subprocess as sp,sys,time
from pathlib import Path
W=Path(os.environ['W'])
O=Path(os.environ['O'])/sys.argv[1]
O.mkdir(exist_ok=False)
def note(*items):
    print(datetime.datetime.now().astimezone().isoformat(timespec='seconds'),*items,flush=True)
def stop(sig,frame):
    raise SystemExit(128+sig)
for s in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
    signal.signal(s,stop)
def pick():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
p=pick()
q=pick()
while p==q: q=pick()
ports={80:p,443:q}
def ss(phase):
    with (O/f'ss-{phase}.txt').open('wb') as f:
        sp.run(['ss','-lntp',f'( sport = :{p} or sport = :{q} )'],stdout=f,stderr=sp.STDOUT)
accel=os.environ.get('ACCEL','kvm')
cmd=['qemu-system-x86_64','-name','B05-06-'+O.name,'-machine','q35','-accel',accel,'-cpu','host' if accel=='kvm' else 'max',
     '-smp','2','-m','2048','-no-user-config','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','stdio',
     '-smbios','type=2,manufacturer=Lab,product=PearlMini',
     '-kernel',str(W/'fw/linux'),'-append','console=ttyS0,115200 loglevel=7 BOOTDEV=/dev/sda1 ROOTDEV=/dev/sda2 panic=5',
     '-drive',f'if=none,id=disk0,file={W}/sata.raw,format=raw','-device','ide-hd,bus=ide.0,drive=disk0',
     '-device','pcie-root-port,bus=pcie.0,id=rp1,addr=13.0,multifunction=on,chassis=1,slot=1',
     '-device','pcie-root-port,bus=pcie.0,id=rp2,addr=13.1,chassis=2,slot=2',
     '-device','pcie-root-port,bus=pcie.0,id=rp3,addr=13.3,chassis=3,slot=3',
     '-netdev',f'user,id=isolated,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{p}-10.0.2.15:80,hostfwd=tcp:127.0.0.1:{q}-10.0.2.15:443',
     '-device','igb,bus=rp3,addr=0.0,netdev=isolated,mac=52:54:00:05:06:01,romfile=']
(O/'qemu.argv').write_text(shlex.join(cmd)+'\n')
(O/'ports.txt').write_text(''.join(f'127.0.0.1:{host} -> 10.0.2.15:{guest}\n' for guest,host in ports.items()))
def curl(guest,tag,path='/'):
    host=ports[guest]
    ssl=guest==443
    cmd=['curl','-q','--noproxy','*','--http1.1','--max-time','8','--connect-timeout','3','--include','--raw','--silent','--show-error','--verbose','-H','Connection: close']
    if ssl: cmd+=['--insecure']
    cmd+=[('https' if ssl else 'http')+f'://127.0.0.1:{host}{path}']
    with (O/(tag+'.txt')).open('wb') as f,(O/(tag+'.trace')).open('wb') as e:
        note(shlex.join(cmd))
        result=sp.run(cmd,stdout=f,stderr=e)
    data=(O/(tag+'.txt')).read_bytes()
    note(tag,'exit',result.returncode,'bytes',len(data),'status',data.partition(b'\r\n')[0][:80])
    # On the second boot follow just the actual same-origin first-run redirect, once.
    if O.name=='second' and tag=='probes':
        target='/admin/passwords.cgi'
        if f'Location: http://127.0.0.1:{host}{target}'.encode() in data.partition(b'\r\n\r\n')[0].split(b'\r\n'):
            curl(guest,'landing',target)
    return data.startswith(b'HTTP/')
serial=O/'console.log'
note('launch',O.name,p,q)
with serial.open('wb') as f,(O/'qemu.stderr').open('wb') as e:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=f,stderr=e)
    try:
        note('pid',proc.pid)
        start=time.monotonic()
        probed=False
        prev=0
        while proc.poll() is None and time.monotonic()-start < 160:
            time.sleep(1)
            log=serial.read_bytes()
            elapsed=int(time.monotonic()-start)
            if elapsed==3: ss('during')
            n=log.count(b'<<<sample-done>>>')
            if n>prev:
                prev=n
                state=log.rsplit(b'<<<state>>>',1)[-1].split(b'<<<initlog>>>')[0]
                note('snapshot',n,'sysinit.done',b'sysinit.done present' in state,'DHCP addr',b'10.0.2.15/' in state)
                if b'10.0.2.15/' in state and b':80 ' in state and not probed:
                    probed=curl(80,'http-'+str(n))
                    if b':443 ' in state: curl(443,'https-'+str(n))
                if n>=4 and probed: break
                if n>=5 and not probed: break
            if b'Kernel panic' in log or log.count(b'Waiting for /dev/sda1')>15: break
        if proc.poll() is None and b'<<<sample-done>>>' in log:
            ss('during')
            curl(80,'probes')
            if b':443 ' in log: curl(443,'https')
    finally:
        if proc.poll() is None:
            note('terminating own VM',proc.pid)
            proc.terminate()
            try: proc.wait(timeout=8)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        note('qemu exit',proc.returncode)
        ss('after')
        data=serial.read_bytes()
        for key in ('netstat','initlog','state','hardware','services'):
            raw=data.split(f'<<<{key}>>>'.encode())
            end=f'<<<end-{key}>>>'.encode()
            blocks=[b.split(end,1)[0].split(b'\n',1)[-1] for b in raw[1:] if end in b]
            if blocks: (O/(key+'.txt')).write_bytes(blocks[-1])
        if proc.returncode: sys.exit(1)
