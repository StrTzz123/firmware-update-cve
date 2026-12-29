"""Run a single ARM guest. Log serial bytes as emitted and curl only its forwarded HTTP port."""
import hashlib, json, os, pathlib, shlex, signal, socket, subprocess, sys, time
from datetime import datetime,timezone
P=pathlib.Path
late = "--late" in sys.argv
out=P(os.environ.get("RESULT_DIR","out"))
if late: out=out/"late"
out.mkdir(exist_ok=True)
kernel=P.home()/"datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
console=out/'console.log'
def now(): return datetime.now(timezone.utc).isoformat()
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
cmd=['qemu-system-arm','-name','B05-15-sysv','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg',
     '-m','512','-smp','1','-display','none','-monitor','none','-no-reboot','-kernel',str(kernel),
     '-initrd',str(P('_work/initramfs.cpio.gz').resolve()),'-append',
     'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/lab/boot loglevel=7 panic=-1',
     '-netdev',f'user,id=n0,restrict=on,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-192.168.0.1:80',
     '-device','virtio-net-device,netdev=n0','-serial',f'file:{console}']
if late:
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        alt=s.getsockname()[1]
    if alt==port: raise RuntimeError('port collision')
    cmd[cmd.index('-netdev')+1]+=f',hostfwd=tcp:127.0.0.1:{alt}-192.168.0.1:8080'
    cmd[cmd.index('-name')+1]='B05-15-late'
meta={'start':now(),'argv':cmd,'host_port':port,'guest':'192.168.0.1:80','http':[]}
if late: meta["static_host_port"]=alt
def save(): (out/'virt.json').write_text(json.dumps(meta,indent=2)+'\n')
def stop(*_): raise SystemExit(1)
for sig in [signal.SIGTERM,signal.SIGHUP]: signal.signal(sig,stop)
def probe(stage,tag,path,source):
    fn=out/f'{stage}-{tag}'
    url=f'http://127.0.0.1:{alt if stage=="static" else port}{path}'
    args=['curl','-q','--noproxy','*','--http1.1','-sS','--connect-timeout','2','--max-time','4',
          '-H','Host: 192.168.0.1','-H','Connection: close','-D',str(fn)+'.headers',
          '-o',str(fn)+'.body',url]
    ts=now()
    cp=subprocess.run(args,capture_output=True)
    def get(suffix):
        f=P(str(fn)+suffix)
        return f.read_bytes() if f.is_file() else b''
    h=get('.headers')
    b=get('.body')
    (out/f'{stage}-{tag}.stderr').write_bytes(cp.stderr)
    with (out/'probes.txt').open('ab') as f:
        f.write(f'\n=== {ts} {stage} ===\n$ {shlex.join(args)}\n'.encode()+h+b+cp.stderr+f'\n[curl rc={cp.returncode}]\n'.encode())
    meta['http'].append(dict(time=ts,stage=stage,path=path,curl_rc=cp.returncode,status=h.partition(b'\r\n')[0].decode('latin1'),
                       body_bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),same_as=source if b and b==(P('_work/rootfs/var/www')/source).read_bytes() else None))
    save()
def snapshot():
    raw=console.read_bytes() if console.exists() else b''
    with (out/'netstat.txt').open('wb') as n:
        for stage in ['sysv','boa','static','final']:
            start=f'=== {stage} netstat ==='.encode()
            end=f'=== {stage} end-netstat ==='.encode()
            if start in raw and end in raw: n.write(raw[raw.index(start):raw.index(end)])
    return raw
console.write_bytes(b'')
(out/'probes.txt').write_bytes(b'')
(out/'virt-command.txt').write_text(shlex.join(cmd)+'\n')
with (out/'qemu.log').open('wb') as err:
    vm=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=err,stderr=subprocess.STDOUT)
    try:
        meta['pid']=vm.pid
        save()
        seen=set()
        start=time.monotonic()
        while vm.poll() is None and time.monotonic()-start < (170 if late else 85):
            raw=console.read_bytes()
            if b'Kernel panic' in raw: time.sleep(1); break
            if b'=== sysv ready ===' in raw and 'sysv' not in seen:
                seen.add('sysv')
                snapshot()
                probe('sysv','root','/','index.htm')
            if b'=== boa ready ===' in raw and 'boa' not in seen:
                seen.add('boa')
                snapshot()
                probe('boa','root','/','index.htm')
                if meta['http'][-1]['status']:
                    probe('boa','login','/en/login.html','en/login.html')
                    probe('boa','maint','/fw_upgrade/MaintJ.htm','fw_upgrade/MaintJ.htm')
            if late and b'=== static ready ===' in raw and 'static' not in seen:
                seen.add('static')
                snapshot()
                probe('static','root','/','index.htm')
                probe('static','login','/en/login.html','en/login.html')
                probe('static','maintenance','/en/maintenance.html','en/maintenance.html')
                probe('static','maint','/fw_upgrade/MaintJ.htm','fw_upgrade/MaintJ.htm')
            if b'=== final ready ===' in raw:
                seen.add('final')
                probe('final','root','/','index.htm')
                break
            time.sleep(.25)
        meta['stages']=sorted(seen)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except subprocess.TimeoutExpired: vm.kill(); vm.wait()
        meta.update(end=now(),returncode=vm.returncode)
        save()
        snapshot()
