#!/usr/bin/env python3
import os,sys,socket,subprocess as sp,signal,time,select,shlex,json,re,datetime
from pathlib import Path
mode=sys.argv[1]
assert mode in ('base','ram','post')
B=Path.cwd()
W=B/'_work'
O=B/'out'/mode
O.mkdir(exist_ok=True)
def log(*a): print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),*a,flush=True)
def stop(sig, frame): raise SystemExit(128+sig)
for sig in [signal.SIGTERM,signal.SIGHUP]: signal.signal(sig,stop)
running=sp.run(['pgrep','-a','qemu-system'],capture_output=True).stdout
if os.fsencode(str(W)+'/') in running: raise RuntimeError('Previous B10-16 VM still active')
socks={gp:socket.socket() for gp in (80,443,8080)}
for s in socks.values(): s.bind(('127.0.0.1',0))
ports={p:s.getsockname()[1] for p,s in socks.items()}
guest='192.168.1.179'
net='user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1,'+','.join(f'hostfwd=tcp:127.0.0.1:{hp}-{guest}:{gp}' for gp,hp in ports.items())
cmd=['qemu-system-arm','-name','B10-16-'+mode,'-no-user-config','-nodefaults','-display','none','-monitor','none','-serial','stdio','-no-reboot','-accel','tcg','-M','virt,highmem=off','-cpu','cortex-a15','-m','512M','-smp','1','-kernel',str(Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'),'-initrd',str(W/(mode+'.cpio')),'-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/lab-init panic=-1','-netdev',net,'-device','virtio-net-device,netdev=n0,mac=52:54:00:10:16:01']
(O/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
(O/'ports.json').write_text(json.dumps(ports,indent=2)+'\n')
for s in socks.values(): s.close()
buf=bytearray()
with open(O/'console.log','wb',buffering=0) as console,open(O/'qemu.stderr','wb') as stderr,open(O/'serial.in','wb') as inputs:
    vm=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=stderr,bufsize=0)
    def recv(t,marker=None):
        until=time.monotonic()+t
        while time.monotonic()<until:
            if marker and marker in buf: return True
            if select.select([vm.stdout],[],[],max(0,until-time.monotonic()))[0]:
                b=os.read(vm.stdout.fileno(),65536)
                if not b: return False
                buf.extend(b); console.write(b)
                if len(buf)>12000000: raise RuntimeError('serial limit')
        return False
    def send(line):
        data=line.encode()+b'\n'
        inputs.write(data); inputs.flush()
        vm.stdin.write(data)
    def capture(stage):
        send('/lab-capture '+stage)
        if not recv(12,b'==LAB_END_'+stage.encode()+b'=='): return False
        for tag,filename in [('LAB','state'),('NET','netstat')]:
            chunk=bytes(buf).split(('=='+tag+'_BEGIN_'+stage+'==').encode())[-1].split(('=='+tag+'_END_'+stage+'==').encode())[0].lstrip(b'\r\n')
            (O/(filename+('-'+stage if stage!='boot' else '')+'.txt')).write_bytes(chunk)
        return True
    def curls(gp,paths):
        with (O/'probes.txt').open('ab') as out:
            for i,path in enumerate(paths):
                url=f'http://127.0.0.1:{ports[gp]}'+path
                c=['curl','-q','--noproxy','*','-i','-sS','--http1.1','--connect-timeout','3','--max-time','7','-H','Host: '+guest+(':'+str(gp) if gp!=80 else ''),'-H','Connection: close',url]
                log('GET',url)
                a=sp.run(c,capture_output=True)
                stem=O/f'get-{gp}-{i}'
                stem.with_suffix('.http').write_bytes(a.stdout)
                stem.with_suffix('.stderr').write_bytes(a.stderr)
                out.write(('$ '+shlex.join(c)+'\n').encode()+a.stdout+a.stderr+f'\n[curl exit={a.returncode}]\n\n'.encode())
                log(a.returncode,a.stdout[:50],a.stderr[:90])
                recv(.1)
    try:
        log(mode,'pid',vm.pid,'forwards',ports)
        if not recv(70,b'Please press Enter to activate this console'):
            log('No askfirst prompt',vm.poll(),buf[-380:])
            sys.exit(2)
        recv(2)
        send('')
        recv(2)
        if not capture('boot'):
            log('capture failed',buf[-450:]);sys.exit(3)
        n=(O/'netstat.txt').read_text(errors='replace')
        log(n[:900])
        ss=sp.run(['ss','-lntp'],capture_output=True).stdout.splitlines(keepends=True)
        (O/'host-ss.txt').write_bytes(b''.join(l for l in ss if f'pid={vm.pid},'.encode() in l))
        if mode!='base' and b'inet addr:192.168.1.179' not in (O/'state.txt').read_bytes():
            log('Restore firmware static IPv4 on virtio eth0 in RAM')
            send('ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up')
            recv(1)
            capture('ipv4')
        gp=8080 if ':8080 ' in n else 80
        paths=['/']
        if f':{gp} ' in n:
            paths+=['/html/top.html','/html/upgrade.html','/html/ota.html']
        curls(gp,paths)
        recv(8 if mode!='base' else 3)
        capture('after')
        send('echo ==DMESG_BEGIN==; dmesg; echo ==DMESG_END==')
        recv(5,b'\n==DMESG_END==')
        if b'\n==DMESG_BEGIN==' in buf:
            (O/'dmesg.log').write_bytes(bytes(buf).split(b'\n==DMESG_BEGIN==')[-1].split(b'\n==DMESG_END==')[0])
        recv(.5)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(5)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        log('QEMU exit',vm.returncode)
        more=vm.stdout.read()
        if more: console.write(more)
