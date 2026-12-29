#!/usr/bin/env python3
"""One foreground ARM VM. Only GET / on this process's loopback forwards."""
import datetime as dt, json, os, re, shlex, shutil, signal, socket, subprocess as sp, sys, time
from pathlib import Path
base=Path.cwd()
out=base/'out'
if len(sys.argv)>1: out=out/sys.argv[1]
out.mkdir(exist_ok=True)
work=base/'_work'
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
log=out/'console.log'
log.write_bytes(b'')
def utc(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def abort(*args): raise SystemExit('stopping')
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(sig,abort)
def reserve():
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    return s
a,b=reserve(),reserve()
ports={80:a.getsockname()[1],443:b.getsockname()[1]}
guest='192.168.0.13'
usernet='user,id=lan,restrict=on,net=192.168.0.0/24,host=192.168.0.1,dns=192.168.0.2,dhcpstart='+guest
for gp,hp in ports.items(): usernet+=f',hostfwd=tcp:127.0.0.1:{hp}-{guest}:{gp}'
cmd=[shutil.which('qemu-system-arm'),'-M','virt,highmem=off','-cpu','cortex-a15','-m','512','-accel','tcg',
     '-nodefaults','-display','none','-monitor','none','-no-reboot','-serial','file:'+str(log),
     '-kernel',str(kernel),'-initrd',str(work/'virt.cpio.gz'),'-pidfile',str(work/'virt.pid'),
     '-append','console=ttyAMA0,115200 rdinit=/lab/init panic=0 loglevel=7',
     '-netdev',usernet,'-device','virtio-net-device,netdev=lan,mac=52:54:00:16:10:01','-device','virtio-rng-device']
record={'start':utc(),'guest':guest,'guest_to_host':ports,'argv':cmd,'probes':[]}
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
def save(): (out/'run.json').write_text(json.dumps(record,indent=2)+'\n')
def probe(stage,vm):
    with (out/'host-ss.txt').open('ab') as f:
        f.write(f'{stage} {utc()} QEMU PID {vm.pid}\n'.encode())
        f.flush()
        res=sp.run(['ss','-ltnp',f'( sport = :{ports[80]} or sport = :{ports[443]} )'],capture_output=True)
        f.write(res.stdout+res.stderr)
    for gp,hp in ports.items():
        if vm.poll() is not None: break
        if not any(f'127.0.0.1:{hp} '.encode() in line and f'pid={vm.pid},'.encode() in line for line in res.stdout.splitlines()):
            record['probes'].append({'stage':stage,'host_port':hp,'skipped':'listener ownership unconfirmed'})
            continue
        tag=f'{stage}-{gp}'
        req=['curl','-q','--noproxy','*','-sv','--http1.1','--connect-timeout','2','--max-time','4',
             '-H','Host: '+guest,'-H','Connection: close','-i','--raw']
        req+=['-k',f'https://127.0.0.1:{hp}/'] if gp==443 else [f'http://127.0.0.1:{hp}/']
        response=sp.run(req,capture_output=True)
        (out/(tag+'.http')).write_bytes(response.stdout)
        (out/(tag+'.curl')).write_bytes(response.stderr)
        with (out/'probes.txt').open('ab') as f:
            f.write(f'\n## {utc()} {tag}\n$ {shlex.join(req)}\n'.encode())
            f.write(response.stderr+response.stdout+f'\n[curl exit={response.returncode}, bytes={len(response.stdout)}]\n'.encode())
        record['probes'].append({'stage':stage,'host_port':hp,'guest_port':gp,'rc':response.returncode,'bytes':len(response.stdout)})
        save()
for name in ['probes.txt','host-ss.txt']: (out/name).write_bytes(b'')
with (out/'qemu.stderr.log').open('wb') as err:
    a.close(); b.close()
    vm=sp.Popen(cmd,cwd=work,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    try:
        record['pid']=vm.pid
        save()
        t=time.monotonic()
        seen=set()
        while vm.poll() is None and time.monotonic()-t<65:
            data=log.read_bytes()
            if b'Kernel panic' in data or len(data)>8_000_000: break
            for stage in ['early','middle','late']:
                if stage not in seen and ('[lab] ENDSNAP '+stage).encode() in data:
                    seen.add(stage)
                    probe(stage,vm)
            if b'[lab] FINISHED' in data:
                record['finished']=True
                break
            time.sleep(.25)
    finally:
        if vm.poll() is None:
            record['stopped_by_runner']=True
            vm.terminate()
            try: vm.wait(timeout=5)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        record.update(end=utc(),returncode=vm.returncode)
        save()
data=log.read_bytes()
for name,x,y in [('netstat.txt',b'NETSTAT',b'ENDNET'),('snapshots.txt',b'SNAP',b'ENDSNAP')]:
    parts=re.findall(rb'(?ms)^\[lab\] '+x+rb' .*?^\[lab\] '+y+rb' [^\n]*\n',data)
    (out/name).write_bytes(b''.join(parts))
print(utc(),out.name,vm.pid,vm.returncode,len(data),'console bytes',record.get('finished',False),record['probes'])
