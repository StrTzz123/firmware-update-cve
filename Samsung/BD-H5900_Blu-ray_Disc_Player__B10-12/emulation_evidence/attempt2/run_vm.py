#!/usr/bin/env python3
"""One isolated ARM guest; capture the console and contact only this guest's local forwards."""
from pathlib import Path
import os, sys, socket, json, subprocess as sp, re, shlex, time, contextlib, signal, datetime
out = Path(sys.argv[1])
out.mkdir(exist_ok=True)
qmp = Path('_work/qmp.sock')
qmp.unlink(missing_ok=True)
def note(s):
    with (out/'run.log').open('a') as f:
        print(datetime.datetime.now().astimezone().isoformat(), s, file=f)
def free():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]
port=free()
cmd = ['qemu-system-arm','-name','B10-12-virt','-no-user-config','-nodefaults','-M','virt',
       '-cpu','cortex-a15','-accel','tcg','-smp','2','-m','1024M','-display','none',
       '-monitor','none','-qmp','unix:'+str(qmp)+',server=on,wait=off','-serial','stdio','-no-reboot',
       '-kernel',os.environ['KERNEL'],'-initrd','_work/boot.cpio',
       '-append','console=ttyAMA0,115200 rdinit=/init loglevel=7 panic=-1',
       '-netdev',f'user,id=n0,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80',
       '-device','virtio-net-device,netdev=n0,mac=52:54:00:0b:10:12','-device','virtio-rng-device']
def hmp(line):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(4)
        s.connect(str(qmp))
        f=s.makefile('rb')
        assert 'QMP' in json.loads(f.readline())
        for req in [{'execute':'qmp_capabilities'}, {'execute':'human-monitor-command','arguments':{'command-line':line}}]:
            s.sendall((json.dumps(req)+'\n').encode())
            while True:
                ans=json.loads(f.readline())
                if 'event' not in ans: break
            if 'error' in ans: raise RuntimeError(ans)
        note(line+' => '+repr(ans))
        return ans['return']
def interrupted(*a):
    raise InterruptedError()
for sig in (signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig,interrupted)
def probe(h,g,path):
    args=['curl','-q','--noproxy','*','--http1.1','--raw','--max-time','6','--connect-timeout','3',
        '-ivsS','-H','Connection: close',f'http://127.0.0.1:{h}'+path]
    r=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE)
    name='get-'+str(g)+'-'+(path[1:] or 'root')
    (out/(name+'.http')).write_bytes(r.stdout)
    (out/(name+'.curl')).write_bytes(r.stderr)
    with (out/'probes.txt').open('ab') as f:
        f.write((f'\n=== guest {g} GET {path} ===\n$ '+shlex.join(args)+'\n').encode())
        f.write(r.stderr+r.stdout+f'\n[curl exit {r.returncode}, {len(r.stdout)} bytes on stdout]\n'.encode())
    return dict(guest_port=g,host_port=h,path=path,curl_exit=r.returncode,stdout_bytes=len(r.stdout),
                status=r.stdout.split(b'\r\n')[0][:100].decode('latin-1'))
con=out/'console.log'
def extract():
    buf=con.read_bytes()
    matches=re.findall(rb'=== netstat [^\r\n]+.*?=== end netstat [^\r\n]+[\r\n]*',buf,re.S)
    (out/'netstat.txt').write_bytes(b''.join(matches))
    return b''.join(matches)
def wait_for(token,limit):
    until=time.monotonic()+limit
    while proc.poll() is None and time.monotonic()<until:
        buf=con.read_bytes()
        if token in buf: return True
        if b'Kernel panic' in buf or len(buf)>8*1024*1024: break
        time.sleep(.3)
    return False
(out/'probes.txt').write_bytes(b'')
(out/'run.log').write_bytes(b'')
note(shlex.join(cmd))
with con.open('wb') as log,(out/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=err)
    try:
        note('pid='+str(proc.pid))
        ready=wait_for(b'=== READY ===',90)
        note('ready marker='+str(ready))
        sockets=extract()
        if proc.poll() is not None or not ready: raise SystemExit('guest not ready')
        fwds={80:port}
        dialports = {int(p,16) for p in re.findall(rb'\[lab\] dial-listen [A-Fa-f0-9]+:([0-9A-Fa-f]{4})',con.read_bytes())}
        for g in sorted(dialports):
            if g in fwds: continue
            h=free()
            if not hmp(f'hostfwd_add n0 tcp:127.0.0.1:{h}-10.0.2.15:{g}').strip():
                fwds[g]=h
        (out/'usernet.txt').write_text(hmp('info usernet'))
        with (out/'host-ss.txt').open('wb') as f:
            for h in fwds.values():
                sp.run(['ss','-ltnp','sport','=',str(h)],stdout=f,stderr=sp.STDOUT)
        results=[]
        for g,h in fwds.items():
            if proc.poll() is not None: break
            results.append(probe(h,g,'/'))
            if g in dialports and results[-1]['status'].startswith('HTTP/'):
                results.append(probe(h,g,'/dd.xml'))
        (out/'manual.json').write_text(json.dumps(dict(guest='10.0.2.15',port_forwards=fwds,probes=results),indent=2)+'\n')
        note('final marker='+str(wait_for(b'=== FINAL ===',26)))
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(5)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        note('QEMU reaped, exit='+str(proc.returncode))
        extract()
        qmp.unlink(missing_ok=True)
