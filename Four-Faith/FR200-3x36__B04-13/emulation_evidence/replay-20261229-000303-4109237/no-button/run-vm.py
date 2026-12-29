#!/usr/bin/env python3
"""One foreground VM per run. Capture serial and only use its own localhost forward."""
from pathlib import Path
import os,sys,subprocess as sp,shlex,signal,socket,json,time,datetime
o=Path(__file__).resolve().parent
w=Path(os.environ['LAB_BASE'])/'_work'
mode=sys.argv[1];d=o/mode
d.mkdir(exist_ok=True)
for p in ('early.sh','observe.sh','pack.py','run-vm.py'):
    (d/p).write_bytes((o/p).read_bytes())
with (d/'pack.log').open('wb') as f:
    sp.run([sys.executable,str(o/'pack.py'),mode],stdout=f,stderr=sp.STDOUT,check=True)
if str(w)+'/' in sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE,text=True).stdout:
    sys.exit('A B04-13 VM is already active')
with socket.socket() as s:
    s.bind(('127.0.0.1',0));port=s.getsockname()[1]
ip='192.168.4.1'
kernel=Path.home()/'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
log=d/'console.log'
cmd=['/usr/bin/qemu-system-mipsel','-M','malta','-cpu','24Kf','-accel','tcg','-m','256','-nodefaults','-no-reboot','-display','none','-monitor','none','-serial','file:'+str(log),'-kernel',str(kernel),'-initrd',str(w/'guest.cpio'),'-append','console=ttyS0,115200 rdinit=/lab/early panic=-1 loglevel=7','-netdev',f'user,id=lan,restrict=on,ipv6=off,net=192.168.4.0/24,host=192.168.4.2,hostfwd=tcp:127.0.0.1:{port}-{ip}:80','-device','pcnet,netdev=lan,mac=52:54:00:04:13:01']
(d/'qemu.txt').write_text(shlex.join(cmd)+'\n')
def stop(sig,frame): raise SystemExit(128+sig)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT): signal.signal(sig,stop)
begin=time.monotonic()
def elapsed():return round(time.monotonic()-begin,2)
res={'mode':mode,'start':datetime.datetime.now().astimezone().isoformat(),'host_port':port,'guest':ip+':80','probes':[]}
with (d/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=err)
    res['pid']=proc.pid
    try:
        sampled=0
        while proc.poll() is None and elapsed()<125:
            time.sleep(.5)
            if not log.exists():continue
            if log.stat().st_size>8*1024*1024:
                res['limit']='serial > 8 MiB';break
            buf=log.read_bytes()
            if 'ss' not in res and elapsed()>1:
                ss=sp.run(['ss','-lntp',f'sport = :{port}'],stdout=sp.PIPE,stderr=sp.STDOUT).stdout
                (d/'ss.txt').write_bytes(ss)
                res['ss']=f'pid={proc.pid},'.encode() in ss
            n=buf.count(b'=== LAB END ===')
            if n>sampled:
                sampled=n
                print(mode,elapsed(),'sample',n,flush=True)
            if (n>=3 or elapsed()>76) and not res['probes'] or (n>=4 or elapsed()>108) and len(res['probes'])==1:
                if proc.poll() is not None:break
                prefix='first-' if not res['probes'] else ''
                curl=['curl','-q','--noproxy','*','--max-time','6','-isSv','-H','Host: '+ip,'-H','Connection: close',f'http://127.0.0.1:{port}/']
                with (d/(prefix+'probes.txt')).open('wb') as f,(d/(prefix+'curl.stderr')).open('wb') as e:
                    rc=sp.run(curl,stdout=f,stderr=e).returncode
                body=(d/(prefix+'probes.txt')).read_bytes()
                res['probes'].append({'s':elapsed(),'command':shlex.join(curl),'exit':rc,'response_bytes':len(body),'status':body.partition(b'\r\n')[0][:100].decode('latin1')})
                print(res['probes'][-1],flush=True)
            if len(res['probes'])>=2 and n>=5:break
    finally:
        res['exited_on_own']=proc.poll() is not None
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=6)
            except sp.TimeoutExpired:proc.kill();proc.wait()
        res.update(qemu_exit=proc.returncode,duration_s=elapsed())
        (d/'result.json').write_text(json.dumps(res,indent=2)+'\n')
        (d/'qemu.after.txt').write_bytes(sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE).stdout)
        if log.exists():
            parts=log.read_bytes().split(b'=== LAB NETSTAT ===')[1:]
            (d/'netstat.txt').write_bytes(b''.join(p.split(b'=== LAB IFCONFIG ===')[0] for p in parts))
            (d/'interfaces.txt').write_bytes(b''.join(p.split(b'=== LAB END ===')[0] for p in log.read_bytes().split(b'=== LAB IFCONFIG ===')[1:]))
print(json.dumps(res))
