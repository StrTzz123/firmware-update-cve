#!/usr/bin/env python3
"""Bounded serial capture and local HTTP check for the B05-21 VM."""
from pathlib import Path
import datetime,os,sys,socket,subprocess as sp,shlex,time,signal,re,json
base=Path(os.environ["LAB"])
os.chdir(base)
work=base/'_work'
out=base/'out'
kind=sys.argv[1] if len(sys.argv)>1 else 'main'
if kind!='main':
    assert re.fullmatch('[a-z0-9_-]+',kind)
    out/=kind
    out.mkdir(exist_ok=True)
assert not any(str(base) in l for l in sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines()),'B05-21 VM running'
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
console=out/'console.log'
console.write_bytes(b'')
qemu=['qemu-system-arm','-name','B05-21-'+kind,'-no-user-config','-nodefaults','-M','virt,highmem=off','-cpu','cortex-a15','-m','768','-accel','tcg','-smp','1','-display','none','-monitor','none','-no-reboot','-serial','file:'+str(console),'-pidfile',str(work/'guest.pid'),'-kernel',str(kernel),'-initrd',str(work/'boot.cpio'),'-append','console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/lab-init panic=-1 loglevel=7','-netdev',f'user,id=lab,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80','-device','virtio-net-device,netdev=lab']
log=open(out/'run.log','w',buffering=1)
def record(*args):
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(),*args,file=log,flush=True)
    print(*args,flush=True)
def stop(*args):
    raise SystemExit(128+args[0])
for sig in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM): signal.signal(sig,stop)
def capture(cmd,filename,err=sp.STDOUT):
    record(shlex.join(cmd))
    with open(out/filename,'wb') as f: r=sp.run(cmd,stdout=f,stderr=err)
    record(filename,'exit',r.returncode)
    return r.returncode
def http(path,filename):
    with open(out/(filename+'.stderr'),'wb') as err:
        return capture(['curl','-q','--noproxy','*','-sS','-i','--max-time','7','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}'+path],filename,err)
record(shlex.join(qemu))
with open(out/'qemu.stderr.log','wb') as err:
    vm=sp.Popen(qemu,stdin=sp.DEVNULL,stdout=err,stderr=err)
try:
    record('pid',vm.pid,'host_port',port)
    start=time.monotonic()
    probed=False
    while vm.poll() is None:
        b=console.read_bytes()
        if b'=== PROBE NOW ===' in b and not probed:
            probed=True
            capture(['ss','-lntp','sport','=',':'+str(port)],'host-ss.txt')
            if vm.poll() is None and f'pid={vm.pid},' in (out/'host-ss.txt').read_text():
                if http('/','probes.txt')==0 and kind not in ('systemd-wait','systemd-once','systemd-compat') and b' 200 ' in (out/'probes.txt').read_bytes()[:32] and b'manage.cgi/' in (out/'probes.txt').read_bytes():
                    http('/manage.cgi/','webmanager.txt')
        if time.monotonic()-start>(265 if kind in ('systemd-wait','systemd-once','systemd-compat') else 90) or len(b)>8000000 or b'Kernel panic - not syncing' in b:
            record('Stopping at time/size/panic limit');break
        time.sleep(.35)
finally:
    if vm.poll() is None:
        vm.terminate()
        try: vm.wait(timeout=5)
        except sp.TimeoutExpired: vm.kill();vm.wait()
    record('VM exit',vm.returncode)
    data=console.read_bytes()
    for stage in (b'before',b'after',b'final'):
        block=re.search(b'=== NETSTAT '+stage+b' ===\r*\n(.*?)=== END NETSTAT '+stage+b' ===',data,re.S)
        if block: (out/('netstat'+('' if stage==b'after' else '-'+stage.decode())+'.txt')).write_bytes(block[1])
    record('serial bytes',len(data))
