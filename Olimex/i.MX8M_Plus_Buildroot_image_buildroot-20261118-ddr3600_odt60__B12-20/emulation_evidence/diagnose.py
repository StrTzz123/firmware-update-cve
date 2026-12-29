#!/usr/bin/env python3
"""Launch one diagnostic VM on the remote host. Collect serial data and curl output."""
import datetime as dt
import json, os, shlex, signal, socket, subprocess as sp, time
from pathlib import Path
W, O = Path(os.environ["W"]), Path(os.environ["O"])
def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")
def stop(*_):
    raise SystemExit("Interrupted")
for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
    signal.signal(sig,stop)
def save():
    (O/'run.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
def ephemeral():
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    return s
with ephemeral() as http, ephemeral() as https:
    ports={80:http.getsockname()[1],443:https.getsockname()[1]}
net='user,model=imx.enet,restrict=on,mac=52:54:00:12:34:56'
for guest,host in ports.items():
    net+=f',hostfwd=tcp:127.0.0.1:{host}-10.0.2.15:{guest}'
console=O/'console.log'
cmd=['qemu-system-aarch64','-M','imx8mp-evk','-accel','tcg','-smp','4','-m','3G',
     '-nodefaults','-display','none','-monitor','none','-serial','null','-serial',f'file:{console}',
     '-no-reboot','-kernel',str(W/'boot/Image'),'-dtb',str(W/'evk.dtb'),
     '-append','console=ttymxc1,115200 earlycon root=/dev/mmcblk2p2 rootwait rw rootfstype=ext4 loglevel=7 panic=0',
     '-drive',f'file={W}/diag.img,if=sd,bus=2,format=raw,id=mmcblk2,snapshot=on',
     '-nic',net,'-pidfile',str(W/'diag.pid')]
(O/'qemu-command.txt').write_text(shlex.join(cmd)+'\n')
result={'started':now(),'machine':'imx8mp-evk','kernel':'sample.fw FAT Image','dtb':'adapted','root':'mmcblk2p2 with S99observe',
        'host_port':ports[80], 'host_bind':'127.0.0.1','guest_to_host_tcp':ports,'requests':[]}
console.write_bytes(b'')
with (O/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    try:
        result['pid']=p.pid
        save()
        start=time.monotonic()
        while b'[B12:ready]' not in console.read_bytes():
            if p.poll() is not None or time.monotonic()-start>70:
                raise RuntimeError('guest diagnostic marker not received; see console.log and qemu.stderr')
            time.sleep(0.2)
        result['guest_ready']=now()
        result['ready_seconds']=round(time.monotonic()-start,2)
        save()
        with (O/'host-ss.txt').open('wb') as ss:
            sp.run(['ss','-lntp',f'( sport = :{ports[80]} or sport = :{ports[443]} )'],stdout=ss,stderr=sp.STDOUT,timeout=3)
        with (O/'probes.txt').open('wb') as log:
            for port,scheme in [(80,'http'),(443,'https')]:
                url=f'{scheme}://127.0.0.1:{ports[port]}/'
                curl=['curl','-q','--noproxy','*','--http1.1','-iv','--connect-timeout','3','--max-time','5',
                      '-H','Host: 10.0.2.15','-H','Connection: close',url]
                rec={'time':now(),'guest_port':port,'url':url,'command':shlex.join(curl)}
                reply=sp.run(curl,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=7)
                (O/(scheme+'-curl.log')).write_bytes(reply.stdout)
                rec.update(curl_exit=reply.returncode)
                result['requests'].append(rec)
                log.write((rec['time']+' $ '+rec['command']+'\n').encode())
                log.write(reply.stdout)
                log.write(f'\ncurl_exit={reply.returncode}\n\n'.encode())
                save()
        p.wait(timeout=48)
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=5)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        result.update(qemu_exit=p.returncode,ended=now())
        data=console.read_bytes()
        result['login_prompt']=b'buildroot login:' in data
        result['power_down']=b'Power down' in data
        for key,out in [('network','network.txt'),('netstat','netstat.txt'),('ss','ss.txt'),
                        ('system','system.txt'),('later','ss-later.txt'),('dmesg','dmesg.log')]:
            begin=f'[B12:{key}:begin]'.encode()
            end=f'[B12:{key}:end]'.encode()
            if begin in data and end in data:
                chunk=data.split(begin,1)[1].split(end,1)[0]
                (O/out).write_bytes(chunk.partition(b'\n')[2])
        save()
print((O/'run.json').read_text())

