"""One isolated ARM virt guest per call, only loopback forwards, no disks or host mounts."""
import json, os, shlex, signal, socket, subprocess, sys, time
from pathlib import Path
base=Path.home()/'lab_runs/B12-09'
work=base/'_work'
if sys.argv[1] not in ('firmware','ram','compat','flash','lan','web','nics','initial-trial'): raise SystemExit('unknown run name')
out=Path(__file__).resolve().parent/sys.argv[1]
out.mkdir(exist_ok=True)
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
console=out/'console.log'
socks=[socket.socket() for _ in range(2)]
for s in socks: s.bind(('127.0.0.1',0))
ports={80:socks[0].getsockname()[1],443:socks[1].getsockname()[1]}
net='user,id=n0,restrict=on,net=192.168.0.0/24,host=192.168.0.2,'+','.join(
    f'hostfwd=tcp:127.0.0.1:{h}-192.168.0.1:{g}' for g,h in ports.items())
if sys.argv[1] in ('lan','web','nics'):
    net=net.replace('192.168.0.2','192.168.1.1').replace('192.168.0.1','192.168.1.2').replace('192.168.0.0','192.168.1.0')
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','512','-smp','1',
     '-nodefaults','-display','none','-monitor','none','-serial','stdio','-no-reboot',
     '-kernel',str(kernel),'-initrd',str(work/'firmware.cpio.gz'),'-append',
     'console=ttyAMA0,115200 rdinit=/b12/init.sh rootfstype=ramfs loglevel=7 panic=0',
     '-netdev',net,'-device','virtio-net-device,netdev=n0','-pidfile',str(work/'native.pid')]
if sys.argv[1]=='nics':
    cmd[cmd.index('virtio-net-device,netdev=n0')]+=',mac=52:54:00:12:34:56'
    for i in (1,2):
        cmd += ['-netdev',f'user,id=n{i},restrict=on,net=10.{i}.0.0/24',
                '-device',f'virtio-net-device,netdev=n{i},mac=52:54:00:12:34:{56+i}']
(out/'qemu.txt').write_text(shlex.join(cmd)+'\n')
status={'forwards':ports}
def finish(signum, frame):
    raise SystemExit(128+signum)
for sig in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]:
    signal.signal(sig,finish)
start=time.monotonic()
for s in socks: s.close()
with console.open('wb') as log, (out/'qemu.stderr').open('wb') as err:
    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=err,cwd=work)
    status['pid']=proc.pid
    try:
        while proc.poll() is None and time.monotonic()-start<(140 if sys.argv[1] in ('lan','web','nics') else 80):
            buf=console.read_bytes()
            if b'[B12] snapshot ready' in buf or b'Kernel panic' in buf: break
            if sys.argv[1]!='firmware' and buf.count(b'NVRAM CRC ERROR')>55:
                status['cutoff']='NVRAM retry loop'
                break
            time.sleep(0.5)
        buf=console.read_bytes()
        status['snapshot']=b'[B12] snapshot ready' in buf
        status['elapsed_to_check_s']=round(time.monotonic()-start,2)
        if proc.poll() is None and b'Kernel panic' not in buf:
            ss=subprocess.check_output(['ss','-lntp'],text=True).splitlines()
            (out/'host-ss.txt').write_text('\n'.join(l for l in ss if f'pid={proc.pid},' in l or l.startswith('State'))+'\n')
            curl=['curl','-q','--noproxy','*','--max-time','8','-sS','-v','-i','--raw',
                  '-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{ports[80]}/']
            if sys.argv[1] in ('lan','web','nics'):
                curl=[arg.replace('Host: 192.168.0.1','Host: 192.168.1.2') for arg in curl]
            status['curl']=shlex.join(curl)
            with (out/'probes.txt').open('wb') as f,(out/'curl.stderr').open('wb') as e:
                status['curl_rc']=subprocess.run(curl,stdout=f,stderr=e).returncode
            if sys.argv[1] in ('lan','web','nics') and b':443 ' in buf:
                https=curl[:-1]+['-k',f'https://127.0.0.1:{ports[443]}/']
                status['curl_https']=shlex.join(https)
                with (out/'https.txt').open('wb') as f,(out/'https.stderr').open('wb') as e:
                    status['https_rc']=subprocess.run(https,stdout=f,stderr=e).returncode
    finally:
        status['stopped_by_runner']=proc.poll() is None
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        status['qemu_rc']=proc.returncode
        status['elapsed_s']=round(time.monotonic()-start,2)
        (out/'result.json').write_text(json.dumps(status,indent=2)+'\n')
        print(status)
buf=console.read_bytes()
for label in ('netstat','ps','network','syslog','mtd-check','dmesg','goahead','state'):
    chunks=buf.split(b'[B12] begin '+label.encode()+b'\r\n')[1:]
    ends=b'[B12] end '+label.encode()
    if chunks:
        (out/(label+'.txt')).write_bytes(b''.join(c.split(ends)[0] for c in chunks if ends in c))
