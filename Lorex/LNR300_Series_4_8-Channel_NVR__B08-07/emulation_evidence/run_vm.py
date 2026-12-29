#!/usr/bin/env python3
"""One foreground QEMU, local-only HTTP forward and bounded observations."""
from pathlib import Path
import sys,subprocess as sp,socket,time,os,shlex,signal,datetime,re
w,out,kernel=map(Path,sys.argv[1:4])
out.mkdir(exist_ok=True)
def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def log(*a): print(now(),*a,flush=True)
def finish(*args): raise InterruptedError('stop requested')
for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM): signal.signal(sig,finish)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
guest='192.168.0.15'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','1024M','-smp','1','-accel','tcg',
     '-nodefaults','-display','none','-no-reboot','-monitor','none','-serial','stdio',
     '-kernel',str(kernel),'-initrd',str(w/'virt.cpio'),'-append',
     'console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs net.ifnames=0 loglevel=7 panic=-1',
     '-netdev',f'user,id=lan,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dhcpstart={guest},hostfwd=tcp:127.0.0.1:{port}-{guest}:80',
     '-device','virtio-net-device,netdev=lan,mac=52:54:00:08:07:01',
     '-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0',
     '-pidfile',str(w/'virt.pid')]
log(shlex.join(cmd))
c=out/'console.log'
with c.open('wb') as serial,(out/'qemu.log').open('wb') as err,(out/'probes.txt').open('wb') as probes,(out/'host-ss.txt').open('wb') as ss:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=serial,stderr=err)
    try:
        log('pid',vm.pid,'host_port',port)
        (out/'host_port.txt').write_text(str(port)+'\n')
        start=time.monotonic()
        seen=None
        probed=0
        while vm.poll() is None and time.monotonic()-start<85:
            time.sleep(0.4)
            data=c.read_bytes()
            if b'[lab] early init' in data and seen is None: seen=time.monotonic()
            if seen is not None and probed<3 and time.monotonic()-seen>(9,20,34)[probed]:
                probed+=1
                ss.write((now()+'\n').encode());ss.flush()
                sp.run(['ss','-lntp','sport','=',str(port)],stdout=ss,stderr=sp.STDOUT,timeout=5)
                url=f'http://127.0.0.1:{port}/'
                curl=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','5','-i','-v','-sS','-H','Host: 192.168.0.1','-H','Connection: close',url]
                log('GET /',probed)
                probes.write((now()+' '+shlex.join(curl)+'\n').encode());probes.flush()
                rc=sp.run(curl,stdout=probes,stderr=sp.STDOUT).returncode
                probes.write(('\nexit='+str(rc)+'\n\n').encode());probes.flush()
            if b'[lab] observations complete' in data and probed>=3: break
            if b'Kernel panic' in data: time.sleep(1); break
    finally:
        if vm.poll() is None:
            log('stop',vm.pid)
            vm.terminate()
            try: vm.wait(timeout=7)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        log('qemu exit',vm.returncode)
netstat=re.findall(rb'=== LISTEN \d+ ===\r?\n(.*?)=== END LISTEN \d+ ===',c.read_bytes(),re.S)
(out/'netstat.txt').write_bytes(b''.join(netstat))
log('netstat captures',len(netstat))
