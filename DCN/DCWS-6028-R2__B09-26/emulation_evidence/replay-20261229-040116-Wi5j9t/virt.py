#!/usr/bin/env python3
"""Boot a firmware cpio under a local ARM BE8 kernel. Keep the NIC isolated."""
import datetime, json, os, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path

w, out = map(Path, sys.argv[1:3])
case = sys.argv[3]
seconds = int(sys.argv[4])
prefix = '' if case == 'observed' else case + '.'
def dest(name):
    return out / (prefix + name)
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
def stop(*_):
    raise SystemExit(130)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
    signal.signal(sig,stop)
stock = case in ('stock','native')
kernel = w/('linux-6.6.90/arch/arm/boot/Image' if case=='stock' else 'virt.uImage')
initrd = w/('root.cpio' if stock else case+'.cpio')
cmdline='console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=8 panic=-1 rootfstype=ramfs '
cmdline+= 'rdinit=/init' if stock else 'rdinit=/lab_early mtdparts="mtdram test device:1m(boot),1m(kernel),-(flash)"'
net='user,id=lab,restrict=on,ipv6=off,net=10.0.2.0/24'
port=None
if not stock:
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    net+=f',hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80'
args=['qemu-system-arm','-name','B09-26-'+case,'-machine','virt,highmem=off','-cpu','cortex-a15','-smp','1','-m','512M',
      '-nodefaults','-display','none','-no-reboot','-monitor','none','-serial','file:'+str(dest('console.log')),
      '-kernel',str(kernel),'-initrd',str(initrd),'-append',cmdline,'-netdev',net,
      '-device','virtio-net-device,netdev=lab,mac=52:54:00:09:26:01']
meta={'case':case,'start':now(),'host_port':port,'command':shlex.join(args),'get':[]}
def save():
    dest('vm.json').write_text(json.dumps(meta,indent=2)+'\n')
save()
with dest('qemu.log').open('wb') as err:
    p=sp.Popen(args,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    start=time.monotonic()
    try:
        meta['pid']=p.pid
        save()
        pending=[20,49,70,87,114] if not stock else []
        while p.poll() is None:
            elapsed=time.monotonic()-start
            if elapsed>=seconds: break
            if pending and elapsed>=pending[0]:
                tick=pending.pop(0)
                ss=sp.run(['ss','-lntp','sport','=',str(port)],capture_output=True)
                dest(f'host-ss-{tick}.txt').write_bytes(ss.stdout+ss.stderr)
                if p.poll() is not None or f'pid={p.pid},'.encode() not in ss.stdout:
                    meta['get'].append({'elapsed_s':tick,'skipped':'QEMU listener ownership not verified'})
                    save()
                    continue
                curl=['curl','-q','-sSvi','--raw','--http1.1','--noproxy','*','--max-time','5',
                      '--connect-timeout','2','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
                with dest(f'curl-{tick}.raw').open('wb') as raw,dest(f'curl-{tick}.stderr').open('wb') as trace:
                    r=sp.run(curl,stdout=raw,stderr=trace,timeout=8)
                data=dest(f'curl-{tick}.raw').read_bytes()
                meta['get'].append({'elapsed_s':tick,'time':now(),'command':shlex.join(curl),'exit':r.returncode,'bytes':len(data)})
                save()
            time.sleep(.25)
    finally:
        meta['stopped_by_runner']=p.poll() is None
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=5)
            except sp.TimeoutExpired:
                p.kill()
        meta['exit']=p.wait()
        meta['end']=now()
        meta['elapsed']=round(time.monotonic()-start,2)
        save()
if not stock:
    with dest('probes.txt').open('wb') as f:
        for row in meta['get']:
            f.write((json.dumps(row)+'\n').encode())
            if 'exit' in row:
                for kind in ('stderr','raw'):
                    f.write(dest("curl-{}.{}".format(row['elapsed_s'],kind)).read_bytes())
            f.write(b'\n')
    data=dest('console.log').read_bytes()
    with dest('netstat.txt').open('wb') as f:
        keep=False
        for line in data.splitlines(keepends=True):
            if b'LAB_NET_BEGIN' in line: keep=True
            if keep: f.write(line)
            if b'LAB_NET_END' in line: keep=False
print(json.dumps(meta,indent=2))
