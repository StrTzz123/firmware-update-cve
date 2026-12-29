#!/usr/bin/env python3
import os, subprocess as sp, socket, shutil, signal, time, json, re, shlex, sys
from pathlib import Path
from datetime import datetime,timezone

B,W,O,K=[Path(os.environ[k]) for k in ('B','W','O','KDIR')]
assert B==Path.home()/'lab_runs/B08-04' and O.is_relative_to(B) and W==B/'_work'
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def stamp(s): print(now(),s,flush=True)
def finish(sig,frame): raise SystemExit(128+sig)
for s in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT): signal.signal(s,finish)
def qprocs():
    return [x for x in sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE,text=True).stdout.splitlines() if str(B)+'/' in x]
assert not qprocs(), 'another B08-04 instance found'
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
cmd=[shutil.which("qemu-system-mips"),"-M","malta","-cpu","24Kf","-m","256M","-smp","1","-accel","tcg",
    "-nodefaults","-display","none","-monitor","none","-no-reboot","-serial","stdio",
    "-kernel",str(K/'vmlinux-4.19.0-21-4kc-malta'),"-initrd",str(W/'boot.cpio.gz'),
    "-append","console=ttyS0,115200 rootfstype=ramfs rdinit=/lab/init panic=-1 loglevel=7",
    "-netdev",f"user,id=lan,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dhcpstart=192.168.0.15,hostfwd=tcp:127.0.0.1:{port}-192.168.0.15:8000",
    "-device","pcnet,netdev=lan,mac=52:54:00:08:04:01","-pidfile",str(W/'vm.pid')]
record=dict(start=now(),host_port=port,guest='192.168.0.15:8000',command=cmd,checks=[])
stamp(shlex.join(cmd))
serial=O/'console.log'
with serial.open('wb') as con,(O/'qemu.stderr').open('wb') as err:
    start=time.monotonic()
    proc=sp.Popen(cmd,stdout=con,stderr=err,stdin=sp.DEVNULL,cwd=W)
    try:
        record['pid']=proc.pid
        stamp(f'QEMU {proc.pid}')
        for tag in ['early','late']:
            mark=('<<< SNAP '+tag).encode()
            while proc.poll() is None and time.monotonic()-start<100:
                data=serial.read_bytes()
                if mark in data or b'Kernel panic' in data: break
                time.sleep(0.4)
            if proc.poll() is not None or mark not in serial.read_bytes():
                stamp('no complete '+tag+' snapshot'); break
            stamp('snapshot '+tag)
            (O/f'host-ss-{tag}.txt').write_bytes(sp.run(['ss','-H','-ltnp',f'sport = :{port}'],stdout=sp.PIPE,stderr=sp.STDOUT).stdout)
            curl=['curl','-q','--noproxy','*','--http1.1','--raw','-i','-v','--connect-timeout','3','--max-time','8','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
            stamp(shlex.join(curl))
            res=sp.run(curl,capture_output=True,timeout=12)
            (O/f'http-{tag}.raw').write_bytes(res.stdout)
            (O/f'curl-{tag}.log').write_bytes(res.stderr)
            check=dict(tag=tag,at=now(),command=curl,rc=res.returncode,bytes=len(res.stdout),status=res.stdout.split(b'\r\n',1)[0][:100].decode('latin1'))
            record['checks'].append(check)
            stamp(str(check))
        time.sleep(1)
    finally:
        if proc.poll() is None:
            stamp(f'SIGTERM to own PID {proc.pid}')
            proc.terminate()
            try: proc.wait(8)
            except sp.TimeoutExpired: proc.kill(); proc.wait()
        record.update(end=now(),qemu_rc=proc.returncode,elapsed_s=round(time.monotonic()-start,2),matching_processes=qprocs())
        stamp(str({k:record[k] for k in ('qemu_rc','elapsed_s','matching_processes')}))
        (O/'manual.json').write_text(json.dumps(record,indent=2)+'\n')
        data=serial.read_bytes()
        for key,name in [('NETSTAT','netstat.txt'),('LINKS','ifconfig.txt'),('SNAP','snapshots.txt')]:
            sections=re.findall(rb'>>> '+key.encode()+rb' (early|late)\r*\n(.*?)<<< '+key.encode()+rb' \1',data,re.S)
            (O/name).write_bytes(b''.join(part for _,part in sections))
        if record['checks']:
            (O/'probes.txt').write_bytes((O/('http-'+record['checks'][-1]['tag']+'.raw')).read_bytes())
        if record['matching_processes']: raise RuntimeError('VM still present')
