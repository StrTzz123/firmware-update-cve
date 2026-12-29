"""Single foreground QEMU, no disk writes or guest egress. Forward to loopback only."""
from pathlib import Path
import os, sys, time, subprocess as sp, json, signal, socket, shlex, re
O,W=map(lambda k:Path(os.environ[k]),['O','W'])
mode=sys.argv[1]
ports=[int(p) for p in sys.argv[2:]]
log=O/('console.'+mode+'.log')
sock=W/'qmp.sock'
sock.unlink(missing_ok=True)
nic='user,id=n0,restrict=on,net=192.168.76.0/24,host=192.168.76.2'+''.join(',hostfwd=tcp:127.0.0.1:0-192.168.76.10:'+str(p) for p in ports)
q=['qemu-system-aarch64','-M','virt','-cpu','cortex-a72','-accel','tcg','-smp','2','-m','2048M','-nodefaults','-display','none','-monitor','none','-no-reboot',
   '-kernel',str(W/'Image'),'-initrd',str(W/(mode+'.cpio.gz')),'-append','console=ttyAMA0,115200 rdinit=/lab/init loglevel=6 panic=-1 net.ifnames=0',
   '-netdev',nic,'-device','virtio-net-device,netdev=n0,mac=52:54:00:02:15:01','-serial','file:'+str(log),
   '-qmp','unix:'+str(sock)+',server=on,wait=off','-pidfile',str(W/(mode+'.pid'))]
if mode=='steady':
    q[q.index('-smp')+1]='4'
if mode in ('extended','steady'):
    q += ['-device','virtio-rng-device']
print(time.strftime('%FT%T%z'),shlex.join(q),flush=True)
def stop(*args): raise SystemExit(130)
for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT): signal.signal(sig,stop)
def qmp():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5); s.connect(str(sock)); f=s.makefile('rb')
        print(f.readline().decode().strip())
        def send(cmd):
            s.sendall(json.dumps(cmd).encode()+b'\r\n')
            while True:
                m=json.loads(f.readline())
                if 'return' in m: return m['return']
                if 'error' in m: raise RuntimeError(m)
        send({'execute':'qmp_capabilities'})
        return send({'execute':'human-monitor-command','arguments':{'command-line':'info usernet'}})
def run_http(mapping):
    with (O/('probes.'+mode+'.txt')).open('wb') as f:
        for guest in ports:
            if guest not in mapping: continue
            host=mapping[guest]
            tls=guest in (443,8001)
            url=('https' if tls else 'http')+'://127.0.0.1:'+str(host)+'/'
            cmd=['curl','-q','--noproxy','*','--http1.1','-sS','-v','-i','--connect-timeout','3','--max-time','6','-H','Host: 192.168.76.10','-H','Connection: close']+(['-k'] if tls else [])+[url]
            if mode=='steady':
                cmd[cmd.index('--max-time')+1]='60' if guest in (8000,8001) else '12'
            f.write(('\n--- guest TCP/%s ---\n$ %s\n'%(guest,shlex.join(cmd))).encode()); f.flush()
            tick=time.monotonic()
            result=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE)
            print('guest TCP',guest,'curl',result.returncode,'seconds',round(time.monotonic()-tick,3),'bytes',len(result.stdout),flush=True)
            (O/f'http.{mode}.{guest}.raw').write_bytes(result.stdout)
            f.write(result.stderr+result.stdout+('\n[curl exit %d]\n'%result.returncode).encode())
os.chdir(W)
log.write_bytes(b'')
p=sp.Popen(q,stdin=sp.DEVNULL)
try:
    print('pid',p.pid,flush=True)
    start=time.monotonic()
    while time.monotonic()-start < int(os.environ.get('BOOT_SECONDS','100')):
        if p.poll() is not None: break
        if b'<<<PROBE>>>' in log.read_bytes(): break
        time.sleep(.5)
    data=log.read_bytes()
    print(time.strftime('%FT%T%z'),'probe-marker',b'<<<PROBE>>>' in data, 'running', p.poll() is None,flush=True)
    if p.poll() is None:
        info=qmp()
        print(info,flush=True)
        mapping={}
        for line in info.splitlines():
            if 'HOST_FORWARD' in line:
                fields=line.split()
                mapping[int(fields[5])]=int(fields[3])
        assert sorted(mapping)==sorted(ports), (mapping,info)
        ss=sp.run(['ss','-H','-lntp'],stdout=sp.PIPE,check=True).stdout.splitlines(keepends=True)
        (O/('host-ss.'+mode+'.txt')).write_bytes(b''.join(x for x in ss if ('pid=%d,'%p.pid).encode() in x))
        run_http(mapping)
        if mode=='extended':
            sp.run([sys.executable,str(O/'check_asset.py'),str(mapping[8000])],check=True)
        if mode=='steady':
            asset_dir=O/'steady-asset'
            asset_dir.mkdir(exist_ok=True)
            sp.run([sys.executable,str(O/'check_asset.py'),str(mapping[8000])],env=dict(os.environ,O=str(asset_dir)),check=True)
            before=log.read_bytes().count(b'<<<AFTER>>>')
            until=time.monotonic()+40
            while p.poll() is None and time.monotonic()<until and log.read_bytes().count(b'<<<AFTER>>>')<=before:
                time.sleep(.5)
        time.sleep(1)
finally:
    if p.poll() is None:
        p.terminate()
        try: p.wait(6)
        except sp.TimeoutExpired: p.kill(); p.wait()
    print(time.strftime('%FT%T%z'),'reaped PID',p.pid,'exit',p.returncode)
    sock.unlink(missing_ok=True)
    parts=re.findall(rb'<<<NETSTAT>>>\r?\n(.*?)<<<ENDNET>>>',log.read_bytes(),re.S)
    if parts: (O/('netstat.'+mode+'.txt')).write_bytes(b''.join(parts))
