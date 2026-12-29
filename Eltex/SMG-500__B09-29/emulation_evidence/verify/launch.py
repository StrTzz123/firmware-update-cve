"""Observe one ARM64 virt guest with the SMG500 kernel and a disposable disk."""
import base64, json, os, re, shlex, signal, socket, subprocess, sys, time
from pathlib import Path
work=Path(os.environ["W"])
trial=sys.argv[1]
dest=Path(os.environ["O"])/trial
assert re.fullmatch('[a-z0-9-]+',trial)
def log(*args):
    print(time.strftime('%FT%TZ',time.gmtime()),round(time.monotonic()-start,2),*args,flush=True)
def stop(sig,frame):
    raise KeyboardInterrupt
def dump(p,data):
    Path(p).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def matching():
    return [x for x in subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines() if 'B09-29' in x]
if matching(): sys.exit('Another B09-29 QEMU is already active.')
dest.mkdir()
os.chdir(dest)
start=time.monotonic()
for sig in [signal.SIGTERM,signal.SIGHUP]:
    signal.signal(sig,stop)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
net=f'user,id=web,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1,hostfwd=tcp:127.0.0.1:{port}-192.168.1.2:80'
opts='console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 root=/dev/ram0 rw rootfstype=ext2 ramdisk_size=131072 panic=1 initcall_blacklist=device_init_module,pcmex_init_module init=/verify-init'
args=['qemu-system-aarch64','-name','B09-29-verify-'+trial,'-machine','virt,highmem=off,gic-version=2','-cpu','cortex-a72','-accel','tcg','-smp','2','-m','1024M','-nodefaults','-no-reboot','-display','none','-monitor','none',
      '-serial','file:console.log','-chardev','file,id=status,path=observer.log','-device','virtio-serial-device','-device','virtconsole,chardev=status',
      '-kernel',str(work/'image/smg500_kernel'),'-initrd',str(work/'observe.gz'),'-append',opts,
      '-drive',f'file={work}/media.raw,if=none,format=raw,id=media,snapshot=on','-device','virtio-blk-device,drive=media',
      '-netdev',net,'-device','virtio-net-device,netdev=web,mac=52:54:00:09:29:01',
      '-netdev','user,id=aux,restrict=on,ipv6=off,net=10.0.5.0/24','-device','virtio-net-device,netdev=aux,mac=52:54:00:09:29:02']
# Linux 4.4 on virt enumerates the virtio-mmio network devices in reverse order.
if trial != 'dual-nic':
    args[-8:] = args[-4:]+args[-8:-4]
Path('qemu.cmd').write_text(shlex.join(args)+'\n')
Path('host_port').write_text(str(port)+'\n')
results=[]
def ss():
    r=subprocess.run(['ss','-lntp','sport = :'+str(port)],capture_output=True)
    with open('ss-host.txt','ab') as f: f.write(r.stdout+r.stderr)
    return any(f'pid={vm.pid},'.encode() in l and f'127.0.0.1:{port}'.encode() in l for l in r.stdout.splitlines())
def probe(idx,path='/'):
    if not ss() or vm.poll() is not None:
        log('skipping GET, no confirmed listener for this VM')
        return
    cmd=['curl','-q','--noproxy','*','--http1.1','--raw','-i','-sS','-v','--connect-timeout','2','--max-time','5','-H','Host: 192.168.1.2','-H','Connection: close',f'http://127.0.0.1:{port}{path}']
    log(shlex.join(cmd))
    r=subprocess.run(cmd,capture_output=True,timeout=8)
    Path(f'curl-{idx}.http').write_bytes(r.stdout)
    Path(f'curl-{idx}.stderr').write_bytes(r.stderr)
    Path(f'curl-{idx}.exit').write_text(str(r.returncode)+'\n')
    results.append(dict(request='GET '+path,file=f'curl-{idx}.http',rc=r.returncode,bytes=len(r.stdout),
                        status=r.stdout.splitlines()[0].decode('latin1') if r.stdout else None))
    log(results[-1])
    if trial=='lab-web' and idx==6 and r.returncode==0 and r.stdout.startswith(b'HTTP/1.0 302 ') and b'\r\nLocation: http://192.168.1.2/login\r\n' in r.stdout:
        probe('login','/login')
def read_observer():
    p=Path('observer.log')
    return p.read_bytes().replace(b'\r',b'') if p.is_file() else b''
with open('qemu.log','wb') as f:
    vm=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
    try:
        log('QEMU started',vm.pid,'host_port',port)
        steps=[4,5,6,7] if trial=='lab-web' else [3,5,7]
        while vm.poll() is None and time.monotonic()-start<100:
            data=read_observer()
            if steps and f'@@done {steps[0]}\n'.encode() in data:
                probe(steps.pop(0))
                continue
            if b'@@done 8\n' in data: break
            time.sleep(0.5)
        if not results and vm.poll() is None: probe(0)
    finally:
        if vm.poll() is None:
            log('terminating',vm.pid)
            vm.terminate()
            try: vm.wait(timeout=7)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        log('reaped',vm.pid,vm.returncode)
        Path('qemu.exit').write_text(str(vm.returncode)+'\n')
        ss()
raw=read_observer()
for fname,content in re.findall(rb'@@begin ([a-z0-9-]+\.(?:txt|http))\n(.*?)@@end \1\n',raw,re.S):
    Path(fname.decode()).write_bytes(base64.b64decode(b''.join(content.split()),validate=True))
nets=sorted(Path('.').glob('netstat-*.txt'))
if nets: Path('netstat.txt').write_bytes(nets[-1].read_bytes())
success=next((r for r in results if r['rc']==0 and r['status'] and r['status'].startswith('HTTP/')),None)
if success: Path('probes.txt').write_bytes(Path(success['file']).read_bytes())
elif results: Path('probes.txt').write_bytes(b''.join(p.read_bytes() for p in sorted(Path('.').glob('curl-*.stderr'))))
guest={p.name:p.read_bytes().splitlines()[0].decode('latin1') for p in sorted(Path('.').glob('*-*.http')) if not p.name.startswith('curl') and p.stat().st_size}
serial=Path("console.log").read_bytes() if Path("console.log").is_file() else b""
dump('result.json',dict(trial=trial,arch='aarch64',pid=vm.pid,exit=vm.returncode,host_port=port,
     forward=f'127.0.0.1:{port} -> 192.168.1.2:80',rootfs_mounted=b'VFS: Mounted root (ext2' in serial,
     partitions=[i for i in range(1,5) if f'EXT4-fs (vda{i}): mounted'.encode() in serial],
     webspp=b'INITING WEBSPP OK' in serial,probes=results,guest=guest,netstat_snapshots=len(nets),
     lab_rule_active=b'@@lab-active' in raw,lab_rules_removed=b'@@lab-in-removed' in raw and b'@@lab-out-removed' in raw,
     hardware_error=b'unable to initialize hardware' in raw))
log('guest',guest,'netstat',len(nets))
