#!/usr/bin/env python3
import os, re, shlex, signal, socket, subprocess as sp, sys, time, json
from pathlib import Path
from datetime import datetime
base=Path.cwd()
mode=sys.argv[1] if len(sys.argv)>1 else 'stock'
assert mode in ('stock','motor','media','focus','static')
out=Path(os.environ.get('B10_OUT',base/'out'))
if mode!='stock': out=out/mode
out.mkdir(exist_ok=True)
console=out/'console.log'
console.write_bytes(b'')
def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')
def local_port():
    s=socket.socket()
    s.bind(('127.0.0.1',0))
    return s
listeners={p:local_port() for p in ([80,8080] if mode!='static' else [8081])}
ports={p:s.getsockname()[1] for p,s in listeners.items()}
net='user,id=n0,ipv6=off,restrict=on'+''.join(f',hostfwd=tcp:127.0.0.1:{v}-10.0.2.15:{p}' for p,v in ports.items())
cmd=['qemu-system-arm','-name','B10-05-'+mode,'-M','virt,highmem=off','-cpu','cortex-a15',
     '-accel','tcg,thread=single','-smp','1','-m','384M','-nodefaults','-display','none','-monitor','none',
     '-serial',f'file:{console}','-no-reboot','-kernel',str(Path.home()/'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'),
     '-initrd',str(base/'_work/boot.cpio'),'-append','console=ttyAMA0,115200 rdinit=/init panic=-1 loglevel=6 b10mode='+mode,
     '-netdev',net,'-device','virtio-net-device,netdev=n0','-device','virtio-rng-device']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
meta={'mode':mode,'start':now(),'host':'127.0.0.1','guest':'10.0.2.15','guest_to_host_tcp':ports,'requests':[]}
def save():
    (out/'vm.json').write_text(json.dumps(meta,indent=2)+'\n')
def stop(sig,frame):
    raise SystemExit(128+sig)
for s in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
    signal.signal(s,stop)
def collect(stage,pg,url):
    port=ports[pg]
    name=f'{stage}-{pg}-'+(url.strip('/') or 'root').replace('/','_')
    args=['curl','-q','--noproxy','*','--http1.1','--raw','-i','-sS','--connect-timeout','2','--max-time','4','-H','Connection: close',f'http://127.0.0.1:{port}{url}']
    start=now()
    p=sp.run(args,capture_output=True,timeout=8)
    (out/(name+'.http')).write_bytes(p.stdout)
    (out/(name+'.stderr')).write_bytes(p.stderr)
    with (out/'probes.txt').open('ab') as f:
        f.write(f'\n=== {start} {stage} guest tcp/{pg} ===\n$ {shlex.join(args)}\n'.encode())
        f.write(p.stdout)
        f.write(b'\n[stderr]\n'+p.stderr+f'[curl exit {p.returncode}, stdout bytes {len(p.stdout)}]\n'.encode())
    meta['requests'].append(dict(time=start,name=name,url=url,guest_port=pg,exit=p.returncode,bytes=len(p.stdout),first_line=p.stdout.partition(b'\r\n')[0][:100].decode('latin1')))
    save()
def wait_marker(marker,limit):
    end=time.monotonic()+limit
    while proc.poll() is None and time.monotonic()<end:
        if marker in console.read_bytes(): return True
        time.sleep(0.25)
    return False
(out/'probes.txt').write_bytes(b'')
for s in listeners.values(): s.close()
with (out/'qemu.log').open('wb') as log:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT,start_new_session=True)
    try:
        meta['pid']=proc.pid
        save()
        print(now(),mode,proc.pid,ports,flush=True)
        for stage in (['late'] if mode=='static' else ['early','late']):
            if not wait_marker(f'[B10] netstat end {stage}'.encode(),45): break
            ss=sp.run(['ss','-H','-lntp'],capture_output=True).stdout.splitlines(keepends=True)
            (out/(stage+'-host-ss.txt')).write_bytes(b''.join(row for row in ss if f'pid={proc.pid},'.encode() in row))
            for pg in ports:
                collect(stage,pg,'/')
            if mode=='static':
                for path in ['/mainpage.html','/ip3js/systemupdate.js']: collect(stage,8081,path)
        try: proc.wait(timeout=28)
        except sp.TimeoutExpired: meta['timeout']=True
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait()
        raw=console.read_bytes()
        blocks=re.findall(rb'\[B10\] netstat begin \w+\r*\n(.*?)\[B10\] netstat end \w+\r*\n',raw,re.S)
        (out/'netstat.txt').write_bytes(b''.join(blocks))
        if b'[B10] hardware trace begin' in raw:
            (out/'devices.log').write_bytes(raw.split(b'[B10] hardware trace begin',1)[1].partition(b'[B10] hardware trace end')[0])
        if b'[B10] dmesg begin' in raw:
            (out/'dmesg.log').write_bytes(raw.split(b'[B10] dmesg begin',1)[1].partition(b'[B10] dmesg end')[0])
        meta.update(end=now(),qemu_exit=proc.returncode,netstat_blocks=len(blocks),poweroff=b'[B10] poweroff' in raw)
        save()
        print(json.dumps(meta,indent=2),flush=True)
        (out/'pgrep.after.txt').write_bytes(sp.run(['pgrep','-a','qemu-system'],capture_output=True).stdout)
        if proc.returncode or not blocks:
            raise SystemExit('See console.log and qemu.log')
