"""Single local-only full-system run and serial/curl evidence capture."""
from pathlib import Path
import datetime, os, socket, subprocess as sp, time, signal, shlex, json, re
w, out = (Path(os.environ[k]) for k in ('W','OUT'))
console = out/'console.log'
log = (out/'run.log').open('w',buffering=1)
def record(s):
    line = datetime.datetime.now().astimezone().isoformat(timespec='seconds')+' '+s
    print(line,flush=True)
    print(line,file=log)
def check():
    p=sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE,text=True)
    ours = [line for line in p.stdout.splitlines() if str(w)+'/' in line]
    if ours: raise RuntimeError('Another VM in the workspace: '+str(ours))
check()
def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGHUP,signal.SIGTERM):
    signal.signal(sig,stop)
with socket.socket() as a, socket.socket() as b:
    for s in (a,b): s.bind(('127.0.0.1',0))
    http, https = a.getsockname()[1], b.getsockname()[1]
ip='192.168.0.10'
ports={'80':http,'443':https}
options='user,id=lab,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dhcpstart='+ip
for gp,hp in ports.items(): options+=f',hostfwd=tcp:127.0.0.1:{hp}-{ip}:{gp}'
cmd=['qemu-system-arm','-name','B08-10-spaceLYnk','-M','virt,highmem=off','-cpu','cortex-a15',
     '-m','512M','-smp','1','-accel','tcg','-nodefaults','-display','none','-monitor','none',
     '-no-reboot','-serial','file:'+str(console),'-pidfile',str(w/'qemu.pid'),
     '-kernel',str(Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'),
     '-initrd',str(w/'initrd.cpio'),'-append','console=ttyAMA0,115200 rdinit=/lab/start net.ifnames=0 loglevel=7 panic=-1',
     '-netdev',options,'-device','virtio-net-device,netdev=lab,mac=52:54:00:08:10:01',
     '-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0']
record(shlex.join(cmd))
(out/'forwards.json').write_text(json.dumps({'host':'127.0.0.1','guest':ip,'port_forwards':ports},indent=2)+'\n')
console.write_bytes(b'')
def serial():
    return console.read_bytes()
def probe():
    raw=out/'http'
    raw.mkdir(exist_ok=True)
    with (out/'ss-host.txt').open('wb') as f:
        sp.run(['ss','-lntp',f'( sport = :{http} or sport = :{https} )'],stdout=f,stderr=sp.STDOUT)
    with (out/'probes.txt').open('wb') as f:
        for proto,port in [('http',http),('https',https)]:
            for endpoint,path in [('root','/'),('apps','/apps/')]:
                name=proto+'-'+endpoint
                args=['curl','-q','--noproxy','*','--http1.1','-v','-i','--raw','--connect-timeout','3','--max-time','7',
                      '-H','Host: '+ip,'-H','Connection: close']
                if proto=='https': args+=['-k']
                args+=[f'{proto}://127.0.0.1:{port}{path}']
                record(shlex.join(args))
                r=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE)
                (raw/(name+'.response')).write_bytes(r.stdout)
                (raw/(name+'.trace')).write_bytes(r.stderr)
                f.write(('$ '+shlex.join(args)+'\n').encode()+r.stderr+b'\n'+r.stdout+f'\n[curl exit {r.returncode}]\n\n'.encode())
                record(f'{name} exit={r.returncode} bytes={len(r.stdout)} '+repr(r.stdout[:70]))
probed=False
with (out/'qemu.log').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    try:
        record('PID '+str(p.pid))
        start=time.monotonic()
        while p.poll() is None and time.monotonic()-start<95:
            data=serial()
            web_seen = (b'0.0.0.0:80 ' in data and b'0.0.0.0:443 ' in data)
            if not probed and (b'=== END STATUS ready' in data or (b'=== END STATUS waiting-4' in data and web_seen) or b'=== END STATUS final' in data):
                probe()
                probed=True
            if b'=== END STATUS final' in data: break
            time.sleep(1)
        if p.poll() is None and not probed: probe()
    finally:
        if p.poll() is None:
            record(f'terminating PID {p.pid}')
            p.terminate()
            try: p.wait(8)
            except sp.TimeoutExpired: p.kill(); p.wait()
        record(f'QEMU exit={p.returncode}')
        check()
        record('no remaining QEMU matching workspace')
data=serial()
for label,dest in [('NETSTAT','netstat.txt'),('IFCONFIG','ifconfig.txt'),('PS','ps.txt'),('SYSLOG','syslog.txt'),('NGINX LOG','nginx.log')]:
    key=label.encode()
    captures=re.findall(b'=== BEGIN '+key+b' ===\r?\n(.*?)=== END '+key+b' ===',data,re.S)
    if captures: (out/dest).write_bytes(captures[-1])
if b'=== END STATUS final' not in data: raise SystemExit('incomplete guest observations, inspect console.log')
