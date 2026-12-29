#!/usr/bin/env python3
"""Single, isolated, bounded QEMU run with raw serial and HTTP capture."""
from pathlib import Path
import os, sys, stat, subprocess as sp, socket, time, shlex, json, signal
base=Path.home()/'lab_runs/B10-04'
out=base/'out/replay-20261229-042136-2632426'
work=base/'_work/b4'
root=work/'rootfs'
kern=Path.home()/'datasets/kernels'
mode=sys.argv[1]
assert mode.isalnum()
d=out/mode
d.mkdir(exist_ok=True)
lim=int(os.environ.get("LAB_SECONDS","33"))
gport=int(os.environ.get("LAB_PORT","80"))
extra={'lab/early':out/'early','lab/observe':out/'observe','lab/netinit':work/'netinit'}
for mod in ('mii.ko','pcnet32.ko'): extra['lab/'+mod]=kern/'malta_419_modules'/mod
ip='192.168.0.1'
gateway='192.168.0.2'
if mode!='stock':
    ip='192.168.1.239'
    gateway='192.168.1.1'
    gport=int(os.environ.get('LAB_PORT','81'))
    extra.update({'lab/labdev.so':work/'labdev.so','lab/nv-0':root/'etc_ro/Wireless/RT2860AP/RT2860_default_esndt'})
    early=work/'early-model'
    early.write_text((out/'early').read_text().replace('192.168.0.1',ip).replace('exec /sbin/init', '''touch /dev/nvram /dev/gpio
echo "[lab] GPIO and NVRAM device model, config from RT2860_default_esndt"
export LD_PRELOAD=/lab/labdev.so
exec /sbin/init'''))
    extra['lab/early']=early
if mode not in ('stock','model'):
    extra['bin/switch']=out/'switch'
    extra['lab/switch']=root/'bin/switch'
if mode in ('idle','keys','verify'):
    extra['lab/labdev.so']=work/'idle.so'
    extra['lab/observe']=out/'observe-long'
if mode in ('keys','verify'):
    extra['lab/labdev.so']=work/'keys.so'
    early.write_text(early.read_text().replace('touch /dev/nvram', 'touch /dev/watchdog /dev/nvram'))
archive=work/'guest.cpio'
with archive.open('wb') as f:
    ino=0
    def align():
        f.write(bytes((-f.tell())%4))
    def add(name,mode,body=b'',dev=(0,0)):
        global ino
        ino+=1
        n=name.encode()+b'\0'
        f.write(b'070701'+b''.join(b'%08x'%i for i in [ino,mode,0,0,1,0,len(body),0,0,*dev,len(n),0]))
        f.write(n);align();f.write(body);align()
    for path in sorted(root.rglob('*')):
        key=path.relative_to(root).as_posix()
        if key in extra: continue
        m=path.lstat().st_mode
        data=os.readlink(path).encode() if stat.S_ISLNK(m) else path.read_bytes() if stat.S_ISREG(m) else b''
        add(key,m,data)
    add('dev/console',stat.S_IFCHR|0o600,dev=(5,1))
    add('dev/null',stat.S_IFCHR|0o666,dev=(1,3))
    add('lab',stat.S_IFDIR|0o755)
    for n,p in extra.items():add(n,stat.S_IFREG|0o755,p.read_bytes())
    add('TRAILER!!!',0)
    f.write(bytes(-f.tell()%512))
with socket.socket() as s:
    s.bind(('127.0.0.1',0));port=s.getsockname()[1]
cmd=['/usr/bin/qemu-system-mipsel','-name','B10-04-'+mode,'-M','malta','-cpu','24Kf','-accel','tcg','-m','256M','-nodefaults','-display','none','-monitor','none','-no-reboot',
    '-serial','file:'+str(d/'console.log'),'-serial','file:'+str(d/'guest.log'),
    '-kernel',str(kern/'vmlinux-4.19.0-21-4kc-malta'),'-initrd',str(archive),
    '-append','console=ttyS0,115200 rdinit=/lab/early loglevel=7 panic=-1',
    '-netdev',f'user,id=lan,restrict=on,ipv6=off,net={gateway[:-1]}0/24,host={gateway},hostfwd=tcp:127.0.0.1:{port}-{ip}:{gport}',
    '-device','pcnet,netdev=lan,mac=52:54:00:10:04:01']
(d/'qemu.argv').write_text(shlex.join(cmd)+'\n')
def running():
    r=sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
    return [x for x in r.stdout.splitlines() if str(base)+'/' in x or 'B10-04-' in x]
if running():sys.exit('B10-04 already running')
def stop(*_):raise KeyboardInterrupt
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGHUP,stop)
meta=dict(mode=mode,guest_ip=ip,host_port=port,guest_port=gport,start=time.strftime('%Y-%m-%dT%H:%M:%S%z'),probes=[])
with (d/'stderr.log').open('wb') as err,(d/'host-ss.txt').open('wb') as ss,(d/'probes.txt').open('wb') as fp:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=err)
    try:
        meta['pid']=p.pid
        first=time.monotonic()
        for n,deadline in enumerate(sorted(set([v for v in (10,20,32,49,65,82,100,120) if v<lim-2]+[lim]))):
            try:
                p.wait(timeout=max(0.05,first+deadline-time.monotonic()))
                break
            except sp.TimeoutExpired:pass
            ssargs=['ss','-lntp','sport','=',':'+str(port)]
            sp.run(ssargs,stdout=ss,stderr=ss)
            args=['curl','-q','--noproxy','*','-sS','-i','--raw','--http1.1','--connect-timeout','2','--max-time','4','-H',f'Host: {ip}','-H','Connection: close',f'http://127.0.0.1:{port}/']
            r=sp.run(args,capture_output=True)
            (d/f'get-{n}.raw').write_bytes(r.stdout)
            (d/f'get-{n}.err').write_bytes(r.stderr)
            fp.write(('\n### +%ss '%deadline+shlex.join(args)+'\n').encode()+r.stdout+r.stderr)
            fp.flush()
            meta['probes'].append(dict(seconds=deadline,rc=r.returncode,received=len(r.stdout),status=r.stdout.split(b'\r\n')[0][:100].decode('latin1')))
            print(mode,meta['probes'][-1],flush=True)
    finally:
        meta['active_at_end']=p.poll() is None
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=5)
            except sp.TimeoutExpired:p.kill();p.wait()
        meta.update(qemu_rc=p.returncode,end=time.strftime('%Y-%m-%dT%H:%M:%S%z'),remaining=running())
        (d/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
        raw=(d/'guest.log').read_bytes() if (d/'guest.log').exists() else b''
        (d/'netstat.txt').write_bytes(b''.join(b'### SOCKETS'+s.split(b'### END')[0] for s in raw.split(b'### SOCKETS')[1:]))
if not meta['active_at_end']:sys.exit('QEMU exited early, see stderr.log/console.log')
