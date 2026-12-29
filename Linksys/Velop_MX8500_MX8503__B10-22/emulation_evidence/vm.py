"""Supervise a single diskless guest. Only issue HTTP GET requests over loopback."""
import os, time, socket, subprocess as sp, shlex, sys, signal, json, re, datetime
from pathlib import Path
work,out,kdir=[Path(os.environ[k]) for k in ('WORK','OUT','KDIR')]
d=out/sys.argv[1]
d.mkdir(exist_ok=True)
def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def abort(*args): raise SystemExit(130)
for signum in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
    signal.signal(signum,abort)
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
cmd=['/usr/bin/qemu-system-arm','-name','B10-22-'+d.name,'-machine','virt,highmem=off','-cpu','cortex-a15',
     '-accel','tcg','-m','768','-smp','2','-no-user-config','-nodefaults','-no-reboot','-display','none',
     '-monitor','none','-serial','stdio','-kernel',str(kdir/'vmlinuz-6.1.0-50-armmp'),'-initrd',str(work/('boot.cpio' if d.name=='run1' else d.name+'.cpio')),
     '-append','console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/lab/init loglevel=7 panic=-1',
     '-netdev',f'user,id=n0,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:{port}-192.168.1.1:80',
     '-device','virtio-net-device,netdev=n0,mac=52:54:00:10:22:01']
(d/'qemu-command.txt').write_text(shlex.join(cmd)+'\n')
serial=d/'console.log'
meta={'start':now(),'guest':'192.168.1.1','guest_port':80,'host':'127.0.0.1','host_port':port,'samples':[]}
def save(): (d/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def probe(label,path):
    args=['curl','-q','--noproxy','*','-sS','--connect-timeout','3','--max-time','10','--http1.1','-H','Host: 192.168.1.1','-H','Connection: close','-i','--raw',f'http://127.0.0.1:{port}'+path]
    t=now()
    r=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE)
    (d/(label+'.http')).write_bytes(r.stdout)
    (d/(label+'.stderr')).write_bytes(r.stderr)
    status=r.stdout.split(b'\r\n')[0][:100].decode('latin1')
    info={'time':t,'label':label,'request':'GET '+path,'rc':r.returncode,'response_bytes':len(r.stdout),'status':status}
    print(info,flush=True)
    with (d/'probes.txt').open('ab') as f:
        f.write(('\n### '+t+' '+label+'\n$ '+shlex.join(args)+'\n').encode()+r.stdout+b'\n[stderr]\n'+r.stderr+f'\n[exit {r.returncode}]\n'.encode())
    meta['samples'].append(info);save()
    return status
def snapshot(tag,b):
    m=re.search(rb'\+\+\+NET '+tag.encode()+rb'\+\+\+\r*\n(.*?)\+\+\+ENDNET '+tag.encode()+rb'\+\+\+',b,re.S)
    if m:
        (d/(tag+'-netstat.txt')).write_bytes(m[1])
        (d/'netstat.txt').write_bytes(m[1])
        return m[1]
(d/'probes.txt').write_bytes(b'')
with serial.open('wb') as log,(d/'qemu.stderr').open('wb') as err, (d/'host-ss.txt').open('w') as ss:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=err)
    try:
        meta['pid']=proc.pid;save()
        print(now(),proc.pid,port,flush=True)
        deadline=time.monotonic()+({'run1':225,'run2':280,'run3':330}[d.name])
        seen=set()
        while proc.poll() is None and time.monotonic()<deadline:
            time.sleep(0.5)
            b=serial.read_bytes()
            for tag in ('early','native','web','late','final'):
                if tag in seen or ('+++END '+tag+'+++').encode() not in b: continue
                seen.add(tag);print(now(),tag,flush=True)
                net=snapshot(tag,b) or b''
                print(now(),tag,file=ss,flush=True)
                sp.run(['ss','-lntp','sport','=',':'+str(port)],stdout=ss,stderr=ss)
                if tag!='early' or b':80 ' in net:
                    status=probe(tag+'-root','/')
                    if status and tag in ('web','late','final'):
                        probe(tag+'-ui','/ui/local/dynamic/index.html')
                        probe(tag+'-upgrade','/fwupdate.html')
            if b'+++COMPLETE+++' in b:
                meta['end_reason']='observer complete';break
            if b'Kernel panic' in b:
                time.sleep(1);meta['end_reason']='panic';break
        else:
            meta['end_reason']='QEMU exit' if proc.poll() is not None else 'observation timeout'
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=8)
            except sp.TimeoutExpired: proc.kill();proc.wait()
        meta.update(end=now(),qemu_exit=proc.returncode);save()
        print(meta['end'],meta.get('end_reason'),proc.returncode,flush=True)
