#!/usr/bin/env python3
"""One isolated TCG guest per invocation. Only HTTP and HTTPS on loopback."""
import os,signal,shlex,subprocess as sp,sys,time,socket,json,re,fcntl
from pathlib import Path
out=Path("out")/sys.argv[1]
out.mkdir(exist_ok=True)
lock=open('_work/qemu.lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
    with socket.socket() as t:
        t.bind(('127.0.0.1',0))
        tls=t.getsockname()[1]
parts='128k(reserved),512k(boot),4096k(system),3072k(cramfs),4096k(config),512k(oem),512k(data),1024k(swap),1024k(log),2048k(app),4096k(update),1024k(appvar),2048k(oldapp),512k(sandbase),512k(sanduser),512k(sandlog),-(rest)'
args='console=ttyAMA0,115200 rdinit=/init-lab loglevel=7 user_debug=8 panic=2 "mtdparts=mtdram test device:'+parts+'"'
cmd=['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-accel','tcg','-smp','1','-m','256M','-no-reboot','-display','none','-monitor','none','-serial','stdio','-kernel','_work/zImage-lab','-initrd','_work/tls.cpio','-append',args,
     '-netdev','user,id=wan,restrict=on,net=192.168.2.0/24','-device','virtio-net-device,netdev=wan,mac=52:54:00:06:06:02',
     '-netdev',f'user,id=lan,restrict=on,net=192.168.1.0/24,hostfwd=tcp:127.0.0.1:{port}-192.168.1.1:80,hostfwd=tcp:127.0.0.1:{tls}-192.168.1.1:443','-device','virtio-net-device,netdev=lan,mac=52:54:00:06:06:01']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
info=dict(host_port=port,https_port=tls,guest='192.168.1.1:80,443',probes=[])
def stop(sig,frame): raise SystemExit(128+sig)
for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
console=out/'console.log'
start=time.monotonic()
with console.open('wb',buffering=0) as log,(out/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=err)
    info['pid']=p.pid
    try:
        seen=set()
        while p.poll() is None and time.monotonic()-start<85:
            time.sleep(.4)
            c=console.read_bytes()
            if b'Kernel panic' in c: continue
            for tag in ('first','second','final'):
                if tag in seen or f'=== END OBS {tag} ==='.encode() not in c: continue
                seen.add(tag)
                with (out/f'ss-host-{tag}.txt').open('wb') as f:
                    sp.run(['ss','-lntp','sport','=',str(port)],stdout=f,stderr=sp.STDOUT)
                curl=['curl','-q','--noproxy','*','--http1.1','--include','--raw','--silent','--show-error','--connect-timeout','2','--max-time','5','-H','Host: 192.168.1.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                resp=sp.run(curl,capture_output=True)
                (out/f'curl-{tag}.txt').write_bytes(resp.stdout)
                (out/f'curl-{tag}.stderr').write_bytes(resp.stderr)
                info['probes'].append(dict(tag=tag,cmd=shlex.join(curl),exit=resp.returncode,bytes=len(resp.stdout),status=resp.stdout.partition(b'\r\n')[0][:128].decode('latin1'),elapsed=round(time.monotonic()-start,3)))
                with (out/f'ss-https-{tag}.txt').open('wb') as f:
                    sp.run(['ss','-lntp','sport','=',str(tls)],stdout=f,stderr=sp.STDOUT)
                curl=curl[:-1]+['--cacert','_work/cert.pem',f'https://127.0.0.1:{tls}/']
                resp=sp.run(curl,capture_output=True)
                (out/f'https-{tag}.txt').write_bytes(resp.stdout)
                (out/f'https-{tag}.stderr').write_bytes(resp.stderr)
                info['probes'].append(dict(tag='tls-'+tag,cmd=shlex.join(curl),exit=resp.returncode,bytes=len(resp.stdout),status=resp.stdout.partition(b'\r\n')[0][:128].decode('latin1'),elapsed=round(time.monotonic()-start,3)))
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=4)
            except sp.TimeoutExpired: p.kill(); p.wait()
        info.update(qemu_exit=p.wait(),elapsed=round(time.monotonic()-start,2))
        (out/'run.json').write_text(json.dumps(info,indent=2)+'\n')
        data=console.read_bytes()
        for m in re.finditer(rb'--- NETSTAT (\w+) ---\r*\n(.*?)--- END NETSTAT \1 ---',data,re.S):
            (out/('netstat-'+m[1].decode()+'.txt')).write_bytes(m[2])
        print(info)
