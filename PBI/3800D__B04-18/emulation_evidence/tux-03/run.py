#!/usr/bin/env python3
"""One local SH4 guest at a time. Capture raw serial, netstat and loopback HTTP."""
import hashlib,json,os,pathlib,shlex,signal,socket,subprocess as sp,time,datetime
P=pathlib.Path
w=P(os.environ['W'])
o=P(os.environ['O'])
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def interrupted(signum,frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,interrupted)
def dump():
    (o/'result.json').write_text(json.dumps(info,indent=2,ensure_ascii=False)+'\n')
with socket.socket() as listener:
    listener.bind(('127.0.0.1',0))
    port=listener.getsockname()[1]
cmd=['qemu-system-sh4','-name','B04-18-SH4','-machine','r2d','-m','64M','-accel','tcg',
     '-no-reboot','-display','none','-monitor','none','-serial','file:'+str(o/'scif0.log'),
     '-serial','file:'+str(o/'console.log'),'-kernel',str(w/'kernel/zImage'),
     '-initrd',str(w/'guest.cpio.gz'),'-append','console=ttySC1,115200 noiotrap rootfstype=ramfs rdinit=/init panic=-1 loglevel=7',
     '-netdev',f'user,id=lan,restrict=on,ipv6=off,net=10.10.70.0/24,host=10.10.70.2,hostfwd=tcp:127.0.0.1:{port}-10.10.70.48:80',
     '-device','rtl8139,netdev=lan,addr=02,mac=52:54:00:04:18:01']
(o/'qemu.command').write_text(shlex.join(cmd)+'\n')
info=dict(arch='sh4',boot='R2D with replacement kernel and initramfs',start=now(),host_port=port,
          forward=f'127.0.0.1:{port} -> 10.10.70.48:80/tcp',probes=[])
def serial():
    p=o/'console.log'
    return p.read_bytes() if p.exists() else b''
def probe():
    args=['curl','-q','--noproxy','*','-i','-sS','--http1.1','--raw','--connect-timeout','3','--max-time','8',
          '-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
    (o/'curl.command').write_text(shlex.join(args)+'\n')
    result=sp.run(args,capture_output=True,timeout=12)
    (o/'probes.txt').write_bytes(result.stdout)
    (o/'curl.stderr').write_bytes(result.stderr)
    header,sep,body=result.stdout.partition(b'\r\n\r\n')
    original=(w/'target/target/web/apache/htdocs/index.html').read_bytes()
    info['probes'].append(dict(request='GET /',curl_exit=result.returncode,
        status=header.partition(b'\r\n')[0].decode('latin1'),response_bytes=len(result.stdout),
        body_bytes=len(body),body_sha256=hashlib.sha256(body).hexdigest(),body_equal_index=bool(sep) and body==original))
    dump()
with (o/'qemu.log').open('wb') as logs:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=logs,stderr=sp.STDOUT)
    try:
        info['pid']=vm.pid
        dump()
        deadline=time.monotonic()+90
        while vm.poll() is None and time.monotonic()<deadline:
            data=serial()
            if b'===== HTTP READY CHECK =====' in data:
                info['checkpoint']=now()
                probe()
                break
            if b'Kernel panic' in data:
                break
            time.sleep(.2)
        if info['probes']:
            try: vm.wait(timeout=25)
            except sp.TimeoutExpired: pass
    finally:
        if vm.poll() is None:
            info['terminated_by_runner']=True
            vm.terminate()
            try: vm.wait(timeout=4)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        info['qemu_exit']=vm.returncode
        info['end']=now()
        data=serial()
        info['guest_done']=b'===== GUEST DONE =====' in data
        a=data.partition(b'===== netstat start =====')[2].partition(b'\n')[2]
        if b'===== netstat end =====' in a:
            (o/'netstat.txt').write_bytes(a.partition(b'===== netstat end =====')[0])
        dump()
print((o/'result.json').read_text())
