"""Run one isolated QEMU guest, preserve raw serial bytes and sample guest state."""
from pathlib import Path
import os, time, subprocess as sp, socket, shlex, json, signal, sys
W=Path(os.environ['W'])
O=Path(os.environ['O'])
D=O/sys.argv[1] if len(sys.argv)>1 else O
D.mkdir(exist_ok=True)
ports={}
socks=[]
for g in (80,443):
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    socks.append(s)
    ports[g]=s.getsockname()[1]
forward='user,id=mgmt,restrict=on'+''.join(f',hostfwd=tcp:127.0.0.1:{h}-10.0.2.15:{g}' for g,h in ports.items())
cmd=['qemu-system-aarch64','-M','virt,gic-version=3','-cpu','cortex-a57','-smp','4','-m','2048','-accel','tcg',
     '-nodefaults','-display','none','-monitor','none','-serial','stdio','-no-reboot',
     '-kernel',str(W/'netboot/debian-installer/arm64/linux'),'-initrd',str(W/'boot.cpio'),
     '-append','earlycon=pl011,mmio32,0x09000000 console=ttyAMA0,115200 loglevel=7 panic=-1 net.ifnames=0',
     '-device','virtio-rng-pci','-device','sdhci-pci','-drive',f'file={W}/sd.raw,format=raw,if=none,id=sd0',
     '-device','sd-card,drive=sd0']
for i,net in enumerate(['hubport,id=lan0,hubid=0','hubport,id=lan1,hubid=1',forward]):
    name=['lan0','lan1','mgmt'][i]
    cmd+=['-netdev',net,'-device',f'virtio-net-pci,netdev={name},mac=52:54:00:14:23:0{i},romfile=']
(D/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
(D/'forwards.json').write_text(json.dumps(ports,indent=2)+'\n')
def probe():
    with (D/'probes.txt').open('wb') as log:
        for guest,host in ports.items():
            proto='http' if guest==80 else 'https'
            argv=['curl','-q','--noproxy','*','-ivS','--max-time','6','--connect-timeout','3',
                  '--http1.1','-H','Host: 192.168.0.1','-H','Connection: close',f'{proto}://127.0.0.1:{host}/']
            log.write(('$ '+shlex.join(argv)+'\n').encode())
            log.flush()
            with (D/f'curl{guest}.out').open('wb') as raw, (D/f'curl{guest}.err').open('wb') as err:
                rc=sp.run(argv,stdout=raw,stderr=err).returncode
            for ext in ('err','out'): log.write((D/f'curl{guest}.{ext}').read_bytes())
            log.write(f'\nexit={rc}\n'.encode())
    with (D/'host-ss.txt').open('wb') as out:
        sp.run(['ss','-lntp','sport','=',str(ports[80]),'or','sport','=',str(ports[443])],stdout=out,stderr=sp.STDOUT)
def stop(signum,frame): raise SystemExit(128+signum)
for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
log=D/'console.log'
start=time.monotonic()
with log.open('wb') as fp,(D/'qemu.stderr').open('wb') as err:
    for s in socks: s.close()
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=fp,stderr=err)
    print('pid',vm.pid,ports,flush=True)
    probed=False
    reason='timeout'
    try:
        while time.monotonic()-start<265:
            b=log.read_bytes()
            if vm.poll() is not None: reason='QEMU exited';break
            if b'=== LAB COMPLETE 2 ===' in b and not probed:
                probe()
                probed=True
            if b'=== LAB COMPLETE 3 ===' in b:
                reason='guest snapshots complete';break
            if b'Kernel panic' in b:
                time.sleep(2);reason='kernel panic';break
            time.sleep(.6)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired: vm.kill();vm.wait()
        status=dict(pid=vm.pid,reason=reason,elapsed_s=round(time.monotonic()-start,2),qemu_return=vm.returncode,probed=probed)
        (D/'vm.json').write_text(json.dumps(status,indent=2)+'\n')
        print(status,flush=True)
b=log.read_bytes()
for name,begin,end in [('netstat.txt','SOCKETS 3','SOCKETS END 3'),('interfaces.txt','LINKS 3','SOCKETS 3'),('processes.txt','STATS 3','LINKS 3'),('dmesg.log','DMESG','DMESG END'),('unix.txt','UNIX','UNIX END')]:
    a=('=== LAB '+begin+' ===').encode()
    z=('=== LAB '+end+' ===').encode()
    if a in b and z in b:
        (D/name).write_bytes(b.split(a,1)[1].split(b'\n',1)[1].split(z,1)[0])
ps=sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE).stdout.splitlines(True)
(D/'pgrep.after').write_bytes(b''.join(row for row in ps if str(W).encode() in row or row.startswith(f'{vm.pid} '.encode())))
print((D/'qemu.stderr').read_text()[-1500:])
