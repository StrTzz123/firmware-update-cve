#!/usr/bin/env python3
"""A single disposable, restricted QEMU guest. Capture both UARTs, probe read-only pages, reap the child."""
from pathlib import Path
import datetime, json, os, re, shlex, signal, socket, subprocess, time
base = Path.home()/'lab_runs/B06-16'
work = base/'_work'
out = Path(__file__).resolve().parent
kernel = Path.home()/'datasets/kernels/vmlinux-4.19.0-21-4kc-malta'
console = out/'console.log'
observer = out/'observer.log'
t0 = time.monotonic()
def log(*values):
    print(datetime.datetime.now().astimezone().isoformat(timespec='seconds'), '+%.1fs'%(time.monotonic()-t0), *values,flush=True)
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGTERM):
    signal.signal(sig,stop)
def read(p):
    return p.read_bytes() if p.is_file() else b''
def capture(label,path):
    url='http://127.0.0.1:%d%s'%(port,path)
    cmd=['curl','-q','--noproxy','*','--include','--raw','--http1.1','--silent','--show-error','--connect-timeout','4','--max-time','18','-H','Host: 192.168.1.1','-H','Connection: close',url]
    log(shlex.join(cmd))
    res=subprocess.run(cmd,capture_output=True)
    (out/(label+'.http')).write_bytes(res.stdout)
    (out/(label+'.stderr')).write_bytes(res.stderr)
    log('curl rc=',res.returncode,'raw bytes=',len(res.stdout),'status=',res.stdout.split(b'\r\n')[0][:100])
    with (out/'probes.txt').open('ab') as dst:
        dst.write(('$ '+shlex.join(cmd)+'\n').encode()+res.stdout+b'\n'+res.stderr+('curl exit=%d\n\n'%res.returncode).encode())
    return res.stdout
def extract():
    stream=read(observer)
    for title,name in [('NETSTAT','netstat'),('PROCESSES','ps'),('NETWORK','network'),('BOOT','mounts'),('LOG','syslog')]:
        parts=re.findall(b'=== '+title.encode()+b' ===\r*\n(.*?)=== END '+title.encode()+b' ===',stream,re.S)
        if parts:
            (out/(name+'.txt')).write_bytes(parts[-1])
            log(name,'complete captures=',len(parts))
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
args=['qemu-system-mipsel','-name','B06-16-TG463','-no-user-config','-M','malta','-cpu','24Kf','-m','256','-accel','tcg','-kernel',str(kernel),'-initrd',str(work/'vendor.cpio.gz'),'-append','console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs panic=0 loglevel=7','-display','none','-monitor','none','-serial','file:'+str(console),'-serial','file:'+str(observer),'-no-reboot','-nic','user,model=pcnet,restrict=on,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:%d-192.168.1.1:80'%port,'-pidfile',str(work/'guest.pid')]
(out/'probes.txt').write_bytes(b'')
log(shlex.join(args))
with (out/'qemu.stderr').open('wb') as err:
    vm = subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=err,stderr=err)
    try:
        log('started pid',vm.pid)
        (out/'forward.json').write_text(json.dumps(dict(pid=vm.pid,host='127.0.0.1',host_port=port,guest='192.168.1.1',guest_port=80),indent=2)+'\n')
        for t in range(155):
            if vm.poll() is not None:
                log('unexpected exit',vm.returncode)
                break
            data = read(console)
            seen = read(observer)
            if b'Kernel panic' in data:
                log('kernel panic, waiting for console flush')
                time.sleep(2)
                break
            if b'System boot complete' in data and b':80 ' in seen:
                log('vendor boot completion and port 80 observed')
                time.sleep(4)
                break
            if t in (25,65,120):
                log('waiting for init, bytes',len(data),len(seen))
            time.sleep(1)
        if vm.poll() is None and b'Kernel panic' not in read(console):
            home=capture('index','/')
            if b'/cgi-bin/luci' in home:
                capture('luci','/cgi-bin/luci')
            # Allow another full process and listener sample after requesting the pages.
            count=read(observer).count(b'=== END SNAPSHOT ===')
            for i in range(26):
                if vm.poll() is not None or read(observer).count(b'=== END SNAPSHOT ===')>count:
                    break
                time.sleep(1)
    finally:
        if vm.poll() is None:
            log('SIGTERM pid',vm.pid)
            vm.terminate()
            try:
                vm.wait(timeout=8)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        log('reaped pid',vm.pid,'rc=',vm.returncode)
        extract()
