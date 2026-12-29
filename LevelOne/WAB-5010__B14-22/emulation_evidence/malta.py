#!/usr/bin/env python3
"""One local Malta boot. Use only the forwarded loopback ports of this process."""
from pathlib import Path
import datetime, json, os, re, shlex, signal, socket, subprocess, time
base = Path.home() / 'lab_runs/B14-22'
os.chdir(base)
out = Path(os.environ.get("B14_OUT",str(base/'out'))).resolve()
assert out.is_relative_to(base/'out')
work = base / '_work'
console = out / 'console.log'
image = work / 'boot.cpio.gz'
kernel = Path.home() / 'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
guest = '192.168.188.253'
extended = os.environ.get('B14_EXTENDED') == '1'
def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def interrupted(*_):
    raise KeyboardInterrupt
signal.signal(signal.SIGTERM, interrupted)
signal.signal(signal.SIGHUP, interrupted)
reservations = []
ports = {}
for gp in [80,443,8080]:
    sk = socket.socket()
    sk.bind(('127.0.0.1',0))
    reservations.append(sk)
    ports[gp] = sk.getsockname()[1]
net = 'user,model=pcnet,restrict=on,net=192.168.188.0/24,host=192.168.188.2'
for gp,hp in ports.items():
    net += f',hostfwd=tcp:127.0.0.1:{hp}-{guest}:{gp}'
cmd = ['/usr/bin/qemu-system-mips','-M','malta','-cpu','24Kf','-m','256',
       '-kernel',str(kernel),'-initrd',str(image),'-append','console=ttyS0 rdinit=/init',
       '-nic',net,'-display','none','-monitor','none','-serial','stdio',
       '-no-reboot','-pidfile',str(work/'malta.pid')]
if extended:
    cmd += ['-serial','file:'+str(out/'services.log')]
(out/'qemu-command.txt').write_text(shlex.join(cmd)+'\n')
state = {'start':stamp(),'guest_ip':guest,'guest_to_localhost':ports,'requests':[]}
def save():
    (out/'run.json').write_text(json.dumps(state,indent=2)+'\n')
def capture(tag,gp,path='/'):
    scheme = 'https' if gp==443 else 'http'
    c = ['curl','-q','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','6',
         '-sS','-i','--raw','-H',f'Host: {guest}','-H','Connection: close']
    if gp == 443:
        c.append('-k')
    c.append(f'{scheme}://127.0.0.1:{ports[gp]}{path}')
    start=stamp()
    r=subprocess.run(c,capture_output=True)
    name = f'{tag}-{gp}'
    (out/(name+'.http')).write_bytes(r.stdout)
    (out/(name+'.stderr')).write_bytes(r.stderr)
    with (out/'probes.txt').open('ab') as f:
        f.write(f'\n=== {start} {name} ===\n$ {shlex.join(c)}\n'.encode())
        f.write(r.stdout)
        f.write(b'\n[stderr]\n'+r.stderr+f'\n[exit {r.returncode}]\n'.encode())
    state['requests'].append(dict(time=start,guest_port=gp,path=path,exit=r.returncode,
        bytes=len(r.stdout),first_line=r.stdout.partition(b'\n')[0][:128].decode('latin1').strip(),
        stderr=r.stderr.decode(errors='replace'),file=name+'.http'))
    save()
(out/'probes.txt').write_bytes(b'')
for sk in reservations: sk.close()
with console.open('wb') as log, (out/'qemu.stderr.log').open('wb') as err:
    p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=err)
    try:
        state['pid']=p.pid
        save()
        deadline=time.monotonic()+ (210 if extended else 120)
        probed=False
        while time.monotonic()<deadline and p.poll() is None:
            data=console.read_bytes()
            if b'Kernel panic' in data:
                time.sleep(2)
                state['stop']='kernel panic'
                break
            if not probed and b'B14: CURL READY' in data:
                probed=True
                for gp in ports:
                    if p.poll() is None: capture('root',gp)
            if b'B14: FINISHED' in data:
                if p.poll() is None: capture('repeat',80)
                state['stop']='observation complete'
                break
            time.sleep(.35)
        else:
            state['stop']='guest exited' if p.poll() is not None else 'timeout'
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        state.update(end=stamp(),qemu_returncode=p.returncode)
        save()
data=console.read_bytes()
for name,body in re.findall(rb'=== B14 BEGIN ([a-z0-9-]+) ===\r*\n(.*?)=== B14 END ===',data,re.S):
    name=name.decode()
    (out/(name+'.txt')).write_bytes(body)
    if name.startswith('ready-'):
        (out/(name[6:]+'.txt')).write_bytes(body)
print(json.dumps(state,indent=2))
