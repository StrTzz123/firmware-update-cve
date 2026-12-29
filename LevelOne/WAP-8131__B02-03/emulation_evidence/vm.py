#!/usr/bin/env python3
"""One foreground VM. No host filesystem, tap, QMP, or WAN access from the guest."""
import datetime as dt, os, shlex,signal,socket,subprocess as sp,sys,time,json,hashlib
from pathlib import Path
w=Path('_work').resolve()
o=Path(sys.argv[2]).resolve()/('run-'+sys.argv[1])
o.mkdir(exist_ok=False)
def now(): return dt.datetime.now().astimezone().isoformat()
def stop(*args): raise SystemExit(2)
for s in (signal.SIGHUP,signal.SIGINT,signal.SIGTERM):signal.signal(s,stop)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
address="192.168.76.10"
url=f'http://127.0.0.1:{port}/'
cmd=['qemu-system-aarch64','-machine','virt,gic-version=3','-cpu','cortex-a57','-accel','tcg','-smp','2','-m','768M',
     '-nodefaults','-display','none','-serial','stdio','-monitor','none','-no-reboot',
     '-kernel',str(w/'linux'),'-initrd',str(w/'fw.cpio.gz'),'-append','console=ttyAMA0,115200 rdinit=/lab/start net.ifnames=0 loglevel=7 panic=1',
     '-netdev',f'user,id=lab,restrict=on,net=192.168.76.0/24,host=192.168.76.2,dhcpstart={address},hostfwd=tcp:127.0.0.1:{port}-{address}:80',
     '-device','virtio-net-device,netdev=lab,mac=52:54:00:02:03:01',
     '-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0',
     '-pidfile',str(w/'qemu.pid')]
console=o/'console.log'
info=dict(start=now(),host_port=port,guest=address,guest_port=80,url=url)
(o/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
def save():
    (o/'result.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
def probe():
    args=['curl','-q','--noproxy','*','--connect-timeout','3','--max-time','7','-sv','--http1.1','-H','Connection: close','-D',str(o/'headers.raw'),'-o',str(o/'body.raw'),'-w','%{http_code} %{size_download} %{time_total}\\n',url]
    (o/'curl.cmd').write_text(shlex.join(args)+'\n')
    with (o/'probes.txt').open('wb') as f:
        p=sp.run(args,stdout=f,stderr=sp.STDOUT,timeout=10)
    info.update(curl_exit=p.returncode,probe_time=now())
    raw=b''
    for filename in ('headers.raw','body.raw'):
        if (o/filename).exists():raw+=(o/filename).read_bytes()
    (o/'http.raw').write_bytes(raw)
    if raw:info['status']=raw.splitlines()[0].decode('latin1')
    if (o/'body.raw').is_file():
        b=(o/'body.raw').read_bytes()
        info.update(body_bytes=len(b),body_sha256=hashlib.sha256(b).hexdigest(),index_match=b==(w/'rootfs/www/index.html').read_bytes())
    save()
with console.open('wb') as f:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT)
    try:
        info['pid']=vm.pid
        save()
        end=time.monotonic()+120
        reason='timeout'
        while vm.poll() is None:
            if time.monotonic()>end:break
            data=console.read_bytes()
            if len(data)>16000000:reason='log limit';break
            if b'LAB: PROBE' in data and 'curl_exit' not in info:
                probe()
            if b'LAB: DONE' in data:
                reason='observation complete'
                break
            time.sleep(.4)
        else: reason='qemu exited'
        info['stop_reason']=reason
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired:
                vm.kill();vm.wait()
        info.update(end=now(),qemu_exit=vm.returncode)
        save()
data=console.read_bytes()
for part,name in [('netstat','netstat.txt'),('interfaces','interfaces.txt'),('ps','ps.txt')]:
    selected=[]
    keep=False
    for line in data.splitlines(keepends=True):
        if line.startswith(b'=== '):
            keep=line.rstrip().endswith(b' '+part.encode()+b' ===')
        if keep: selected.append(line)
    (o/name).write_bytes(b''.join(selected))
print(info)
