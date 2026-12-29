"""Run exactly one isolated system VM. Usage: run_vm.py WORK VERSION KDIR DEST KIND SECONDS"""
import datetime,json,os,re,shlex,signal,socket,subprocess,sys,time
from pathlib import Path
work,v,kdir,d,kind,seconds=sys.argv[1:]
work,kdir,d=map(Path,(work,kdir,d))
d.mkdir(exist_ok=True,parents=True)
assert kind in ('vendor','malta','native')
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,stop)
kernel=kdir/'vmlinux-4.19.0-21-4kc-malta'
if kind=='vendor':
    kernel=work/(v+'.elf')
rdinit='/lab/start' if kind=='malta' else '/init'
cmd=['qemu-system-mips','-name','B16-27-v'+v,'-M','malta','-cpu','24Kf','-m','256','-smp','1',
     '-accel','tcg','-nodefaults','-display','none','-monitor','none','-no-reboot',
     '-kernel',str(kernel),'-initrd',str(work/(v+'.cpio.gz')),
     '-append','console=ttyS0,115200 rdinit='+rdinit+' loglevel=7 panic=0',
     '-serial','file:'+str(d/'console.log'),'-serial','file:'+str(d/'observer.log')]
port=None
if kind=='malta':
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    cmd+=['-nic',f'user,model=pcnet,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:{port}-192.168.1.1:80']
else:
    cmd+=['-nic','none']
meta=dict(version=v,kind=kind,start=now(),argv=cmd,host_port=port,limit_s=int(seconds),probes=[])
def save():
    (d/'vm.json').write_text(json.dumps(meta,indent=2)+'\n')
(d/'qemu.command').write_text(shlex.join(cmd)+'\n')
save()
proc=None
try:
    with (d/'qemu.stderr').open('wb') as log:
        proc=subprocess.Popen(cmd,cwd=work,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    start=time.monotonic()
    meta['pid']=proc.pid
    save()
    for target in ([9,27,61,93] if port else [])+[int(seconds)]:
        if target>int(seconds): continue
        try:
            proc.wait(timeout=max(0,start+target-time.monotonic()))
            break
        except subprocess.TimeoutExpired:
            pass
        if target==int(seconds): break
        ss=['ss','-H','-lntp','sport','=',':'+str(port)]
        listening=subprocess.run(ss,capture_output=True)
        with (d/'host-ss.txt').open('ab') as f:
            f.write(listening.stdout+listening.stderr)
        if proc.poll() is not None or ('pid='+str(proc.pid)+',').encode() not in listening.stdout:
            meta['probes'].append(dict(at=now(),skipped='own loopback forward not confirmed'))
            continue
        curl=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','5','-iv','--raw',
              '-H','Host: 192.168.1.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
        result=subprocess.run(curl,capture_output=True)
        tag=f'curl-{target}s'
        (d/(tag+'.stdout')).write_bytes(result.stdout)
        (d/(tag+'.stderr')).write_bytes(result.stderr)
        with (d/'probes.txt').open('ab') as f:
            f.write(('\n$ '+shlex.join(curl)+'\n').encode()+result.stderr+result.stdout+f'\nexit={result.returncode}\n'.encode())
        meta['probes'].append(dict(at=now(),tag=tag,argv=curl,rc=result.returncode,bytes=len(result.stdout)))
        save()
finally:
    if proc is not None:
        meta['stopped_by_runner']=proc.poll() is None
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        meta['qemu_exit']=proc.returncode
        meta['elapsed_s']=round(time.monotonic()-start,2)
    meta['end']=now()
    save()
    if (d/'observer.log').exists():
        raw=(d/'observer.log').read_bytes()
        chunks=re.findall(rb'<<<NETSTAT>>>\r?\n(.*?)<<<ENDNET>>>',raw,re.S)
        if chunks: (d/'netstat.txt').write_bytes(b''.join(chunks))
    print(d,meta.get('pid'),meta.get('elapsed_s'),meta.get('qemu_exit'),port,flush=True)
