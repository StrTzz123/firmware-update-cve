"""One short-lived full-system VM. Guest LAN and host forwarding stay local."""
from pathlib import Path
import os, shlex, signal, socket, subprocess, sys, time, re
O = Path(__file__).resolve().parent
W = Path.home()/'lab_runs/B02-23/_work'
K = Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
tag = sys.argv[1] if len(sys.argv)>1 else ''
def log(name):
    p = O/name
    return p.with_name(p.stem + ('.'+tag if tag else '') + p.suffix)
console=log('console.log')
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,stop)
ports={}
holds=[]
addr='192.168.0.1' if tag in ('first','compat') else '192.168.0.99'
for g in ([80,5555] if tag in ('first','compat') else [80,5555,2000]):
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    ports[g]=s.getsockname()[1]
    holds.append(s)
network='user,id=net0,restrict=on,net=192.168.0.0/24,host=192.168.0.2'
for g,h in ports.items():
    network+=f',hostfwd=tcp:127.0.0.1:{h}-{addr}:{g}'
args=['qemu-system-arm','-M','virt','-cpu','cortex-a15','-accel','tcg','-m','256M','-smp','1','-nodefaults','-no-reboot',
      '-display','none','-monitor','none','-serial',f'file:{console}','-kernel',str(K),'-initrd',str(W/'virt.cpio.gz'),
      '-append','console=ttyAMA0,115200 rdinit=/init panic=-1 loglevel=7',
      '-netdev',network,'-device','virtio-net-device,netdev=net0,mac=52:54:00:02:23:01']
if tag not in ('first','compat'):
    args.extend(['-device','virtio-serial-device,id=vserial','-chardev',f"file,id=applog,path={log('application.log')}",'-device','virtserialport,bus=vserial.0,nr=1,chardev=applog,name=lab.log'])
with log('qemu.log').open('wb',buffering=0) as q,log('probes.txt').open('wb',buffering=0) as probes,log('host-ss.txt').open('wb',buffering=0) as hs:
    def record(f,t):
        f.write((t+'\n').encode())
    record(q,shlex.join(args))
    for s in holds: s.close()
    p=subprocess.Popen(args,cwd=W,stdin=subprocess.DEVNULL,stdout=q,stderr=subprocess.STDOUT)
    try:
        started=time.monotonic()
        record(q,f'pid={p.pid}')
        for i in range(420):
            if p.poll() is not None: break
            if console.exists() and b'=== LAB: HTTP window ===' in console.read_bytes(): break
            time.sleep(.2)
        record(q,'elapsed_to_check=%.2f'%(time.monotonic()-started))
        if p.poll() is None:
            for g,h in ports.items():
                cmd=['ss','-ltnp','sport','=',f':{h}']
                record(hs,'$ '+shlex.join(cmd))
                status=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=5)
                hs.write(status.stdout)
                if f'pid={p.pid},'.encode() not in status.stdout:
                    record(probes,f'Skip {g}: QEMU listener not confirmed')
                    continue
                cmd=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','5','-sSiv','--http1.1','-H',f'Host: {addr}','-H','Connection: close',f'http://127.0.0.1:{h}/']
                record(probes,f'\n=== 127.0.0.1:{h} -> {addr}:{g} ===\n$ '+shlex.join(cmd))
                with log(f'http-{g}.raw').open('wb') as raw,log(f'curl-{g}.log').open('wb') as err:
                    rc=subprocess.run(cmd,stdout=raw,stderr=err,timeout=8).returncode
                probes.write(log(f'curl-{g}.log').read_bytes())
                probes.write(log(f'http-{g}.raw').read_bytes())
                record(probes,f'\ncurl exit={rc}')
            if not tag and log('http-80.raw').exists() and b'Location: http://192.168.0.99/login.asp' in log('http-80.raw').read_bytes():
                subprocess.run(['bash',str(O/'login-check.sh')],stdout=hs,stderr=q,timeout=10)
                if log('login.raw').exists():
                    record(probes,'\n=== GET /login.asp via the same loopback forwarding ===')
                    probes.write(log('curl-login.log').read_bytes())
                    probes.write(log('login.raw').read_bytes())
                    record(probes,'\ncurl exit='+log('login.exit').read_text().strip())
        try: p.wait(timeout=36)
        except subprocess.TimeoutExpired: record(q,'shutdown timeout')
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
        record(q,f'qemu rc={p.returncode} elapsed={time.monotonic()-started:.2f}')
        if console.exists():
            buf=console.read_bytes()
            with log('netstat.txt').open('wb') as f:
                for m in re.finditer(rb'=== LAB: (?:after rcS|first app snapshot|netstat begin|netstat final) ===.*?(?==== LAB: |\Z)',buf,re.S): f.write(m[0])
