"""Run one local-only full-system VM, capture serial, check the root document, and reap the child."""
import datetime,hashlib,json,os,re,shlex,signal,subprocess as sp,sys,time
from pathlib import Path
base=Path.cwd()
work=base/'_work'
tag=sys.argv[1]
assert re.fullmatch('[a-z0-9-]+',tag)
mode=sys.argv[2]
assert mode in ['stock','ports','final']
d=base/'out'/tag
d.mkdir(exist_ok=False)
kernel=Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
initrd=work/(mode+'.cpio.gz')
assert kernel.is_file() and initrd.is_file()
def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def own():
    return [s for s in sp.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines() if str(base)+'/' in s]
if own(): raise SystemExit('An earlier B11-21 VM is still running')
def on_signal(sig,frame): raise SystemExit(128+sig)
for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]: signal.signal(sig,on_signal)
cmd=['/usr/bin/qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a7','-smp','2','-accel','tcg','-m','512M','-nodefaults','-display','none','-monitor','none','-serial','stdio','-no-reboot','-kernel',str(kernel),'-initrd',str(initrd),'-append','console=ttyAMA0,115200 rdinit=/b11/bootstrap.sh rootfstype=ramfs panic=-1 loglevel=7 net.ifnames=0','-netdev','user,id=n0,restrict=on,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:0-192.168.0.13:80','-device','virtio-net-device,netdev=n0,mac=52:54:00:11:21:01','-netdev','user,id=n1,restrict=on,net=192.168.1.0/24,host=192.168.1.2','-device','virtio-net-device,netdev=n1,mac=52:54:00:11:21:02','-pidfile',str(work/'qemu.pid')]
if mode=='final':
    # ARM virtio-mmio is enumerated in reverse creation order on this kernel.
    nic=[i+1 for i,a in enumerate(cmd) if a=='-device']
    cmd[nic[0]],cmd[nic[1]]=cmd[nic[1]],cmd[nic[0]]
(d/'argv.txt').write_text(shlex.join(cmd)+'\n')
serial=d/'console.log'
info={'start':now(),'mode':mode,'guest':'192.168.0.13:80','host_port':None,'probes':[]}
def ss(pid):
    s=sp.run(['ss','-H','-lntp'],capture_output=True,text=True,check=True).stdout
    return ''.join(t for t in s.splitlines(keepends=True) if 'pid='+str(pid)+',' in t)
def probe(p,idx):
    port=info['host_port']
    assert port and (':'+str(port)+' ') in ss(p.pid) and p.poll() is None
    fn='get'+str(idx)
    args=['curl','-q','--noproxy','*','-sS','--http1.1','--max-time','6','--connect-timeout','3','--raw','-i','-v','-H','Host: 192.168.0.13','-H','Connection: close','http://127.0.0.1:'+str(port)+'/']
    row={'at':now(),'cmd':shlex.join(args)}
    r=sp.run(args,capture_output=True,timeout=10)
    (d/(fn+'.raw')).write_bytes(r.stdout)
    (d/(fn+'.stderr')).write_bytes(r.stderr)
    status,_,body=r.stdout.partition(b'\r\n\r\n')
    page=Path('_work/latest/rootfs/program/www/index.html').read_bytes()
    row.update(exit=r.returncode,status=status.split(b'\r\n')[0].decode('latin1'),raw_bytes=len(r.stdout),body_bytes=len(body),body_sha256=hashlib.sha256(body).hexdigest(),index_sha256=hashlib.sha256(page).hexdigest(),matches_index=body==page)
    info['probes'].append(row)
    with (d/'probes.txt').open('ab') as f:
        f.write(('\n$ '+row['cmd']+'\n').encode()+r.stderr+b'\n--- stdout ---\n'+r.stdout+('\n--- curl exit %s ---\n'%r.returncode).encode())
    print(row,flush=True)
with serial.open('wb') as so,(d/'qemu.stderr').open('wb') as se:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=so,stderr=se)
    info['pid']=p.pid
    print(tag,'pid',p.pid,now(),flush=True)
    try:
        deadline=time.monotonic()+115
        while time.monotonic()<deadline and p.poll() is None:
            time.sleep(.4)
            if not info['host_port']:
                s=ss(p.pid)
                m=re.search(r'127\.0\.0\.1:(\d+)\s',s)
                if m:
                    (d/'host-ss.txt').write_text(s)
                    info['host_port']=int(m[1])
                    print(s,flush=True)
            raw=serial.read_bytes()
            if b'=== B11 PROBE NOW ===' in raw and not info['probes']:
                probe(p,1)
            if b'=== B11 OBSERVATION DONE ===' in raw:
                if info['probes']: probe(p,2)
                info['observation_done']=True
                break
            if b'Kernel panic' in raw: break
        else:
            info['stop_reason']='exited' if p.poll() is not None else 'observation timeout'
    finally:
        if p.poll() is None:
            info['host_sent']='SIGTERM'
            p.terminate()
            try: p.wait(timeout=6)
            except sp.TimeoutExpired:
                p.kill()
                info['host_sent']='SIGKILL'
        info['qemu_exit']=p.wait()
        info['end']=now()
        info['pgrep_after']=own()
        (d/'result.json').write_text(json.dumps(info,indent=2)+'\n')
        raw=serial.read_bytes()
        for key,name in [(b'NET','netstat.txt'),(b'STATE','state.txt')]:
            blocks=re.findall(rb'=== B11 '+key+rb' \w+ BEGIN ===.*?=== B11 '+key+rb' \w+ END ===\r*\n?',raw,re.S)
            (d/name).write_bytes(b'\n'.join(blocks))
        print('end',now(),info.get('stop_reason'),info['pgrep_after'],flush=True)
if not info.get('observation_done'): sys.exit(2)
