#!/usr/bin/env python3
import time, os, socket, subprocess as sp, signal, re, json, shlex, sys
from pathlib import Path
from datetime import datetime, timezone
B=Path(__file__).resolve().parent.parent
W=B/'_work'
O=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else B/'out'
assert (B/'out')==O or B/'out' in O.parents
O.mkdir(exist_ok=True)
def log(*items):
    print(datetime.now(timezone.utc).isoformat(),*items,flush=True)
def interrupted(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGTERM):
    signal.signal(sig,interrupted)
with socket.socket() as one, socket.socket() as two:
    one.bind(('127.0.0.1',0)); two.bind(('127.0.0.1',0))
    http,https=one.getsockname()[1],two.getsockname()[1]
serial=O/'console.log'
serial.write_bytes(b'')
net=f'user,id=slirp,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{http}-10.0.2.15:8181,hostfwd=tcp:127.0.0.1:{https}-10.0.2.15:5443'
cmd=['qemu-system-aarch64','-no-user-config','-nodefaults','-machine','virt','-cpu','cortex-a57',
     '-accel','tcg','-smp','2','-m','2048','-display','none','-monitor','none','-serial','file:'+str(serial),
     '-no-reboot','-netdev',net,'-device','virtio-net-device,netdev=slirp',
     '-kernel',str(W/'linux'),'-initrd',str(W/'tos.cpio'),
     '-append','console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/init panic=-1 loglevel=8 init_debug=2 ignore_loglevel']
(O/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
log('exec',shlex.join(cmd))
meta={'host_port':http,'host_tls_port':https,'port_forwards':{str(http):8181,str(https):5443},'requests':[]}
def observe_host():
    args=['ss','-lntp',f'( sport = :{http} or sport = :{https} )']
    with (O/'host_ss.txt').open('wb') as out:
        sp.run(args,stdout=out,stderr=sp.STDOUT)
def probe(scheme,port,name,path='/'):
    args=['curl','-q','--noproxy','*','-sS','-i','--http1.1','--raw','--connect-timeout','3','--max-time','10',
          '-H','Connection: close']
    if scheme=='https': args.append('--insecure')
    args.append(f'{scheme}://127.0.0.1:{port}{path}')
    log(shlex.join(args))
    res=sp.run(args,capture_output=True)
    (O/(name+'.raw')).write_bytes(res.stdout)
    (O/(name+'.stderr')).write_bytes(res.stderr)
    with (O/'probes.txt').open('ab') as report:
        report.write(('$ '+shlex.join(args)+'\n').encode()+res.stdout+b'\n'+res.stderr+f'\n[exit={res.returncode}]\n'.encode())
    item=dict(name=name,exit=res.returncode,bytes=len(res.stdout),status=res.stdout[:100].split(b'\r\n')[0].decode('latin1'))
    meta['requests'].append(item)
    log(item)
(O/'probes.txt').write_bytes(b'')
t0=time.monotonic()
with (O/'qemu.log').open('wb') as err:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT,start_new_session=True)
    try:
        meta['pid']=vm.pid
        log('pid',vm.pid)
        done=False
        while time.monotonic()-t0<230 and vm.poll() is None:
            data=serial.read_bytes()
            if b'=== B15 ready END ===' in data and not done:
                log('ready snapshot')
                observe_host()
                probe('http',http,'http')
                probe('https',https,'https')
                ui=sp.run(['bash',str(B/'out/check_ui.sh'),str(O)])
                log('UI check',ui.returncode)
                for name in ('complete','enter','wizard'):
                    raw=O/(name+'.raw')
                    if not raw.exists():
                        continue
                    data=raw.read_bytes()
                    item=dict(name=name,bytes=len(data),status=data[:100].split(b'\r\n')[0].decode('latin1'))
                    meta['requests'].append(item)
                    log(item)
                done=True
            if b'=== B15 observation finished ===' in data:
                log('observation finished')
                break
            time.sleep(.5)
    finally:
        if vm.poll() is None:
            log('stop pid',vm.pid)
            vm.terminate()
            try: vm.wait(timeout=8)
            except sp.TimeoutExpired:
                vm.kill(); vm.wait()
        meta.update(exit=vm.returncode,elapsed_s=round(time.monotonic()-t0,2))
        log('reaped',vm.pid,vm.returncode)
        (O/'vm.json').write_text(json.dumps(meta,indent=2)+'\n')
        snapshots=re.findall(rb'=== B15 netstat [^\r\n]* BEGIN ===.*?=== B15 netstat [^\r\n]* END ===\r?\n',serial.read_bytes(),re.S)
        (O/'netstat.txt').write_bytes(b''.join(snapshots))
