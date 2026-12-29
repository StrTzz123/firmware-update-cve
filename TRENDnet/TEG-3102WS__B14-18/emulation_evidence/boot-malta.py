#!/usr/bin/env python3
import os, time, subprocess as sp, signal, shlex, json, socket, hashlib, re
from pathlib import Path
w,o=Path(os.environ['W']),Path(os.environ['O'])
kernel=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
def now(): return time.strftime('%FT%T%z')
def finish(*_): raise SystemExit(2)
signal.signal(signal.SIGTERM,finish)
signal.signal(signal.SIGHUP,finish)
ports={}
for guest in (80,8000):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        ports[guest]=s.getsockname()[1]
assert len(set(ports.values()))==2
net='user,id=b14,restrict=on,'+','.join('hostfwd=tcp:127.0.0.1:%d-10.0.2.15:%d'%(v,k) for k,v in ports.items())
con=o/'console.log'
cmd=['qemu-system-mips','-name','B14-18','-M','malta','-cpu','24Kf','-m','256M','-smp','1','-no-reboot','-display','none','-serial','file:'+str(con),'-monitor','stdio','-kernel',str(kernel),'-initrd',str(w/'malta.cpio.gz'),'-append','console=ttyS0,115200 rdinit=/b14/init rootfstype=ramfs loglevel=7 panic=0','-netdev',net,'-device','pcnet,netdev=b14']
(o/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
log=(o/'run.log').open('w',buffering=1)
def note(*args): print(now(),*args,file=log)
summary={'start':now(),'host':'127.0.0.1','guest':'10.0.2.15','port_forwards':ports,'probes':[]}
def save(): (o/'malta.json').write_text(json.dumps(summary,indent=2)+'\n')
def probe(stage,guest,dest='/'):
    host=ports[guest]
    key=stage+'-'+str(guest)+('-index' if dest=='/' else '-asset' if dest=='/asset-manifest.json' else '-'+dest[1:].replace('/','_'))
    url=f'http://127.0.0.1:{host}'+dest
    args=['curl','-q','--noproxy','*','-sS','-i','--http1.1','--connect-timeout','3','--max-time','6','-H','Host: 10.0.2.15','-H','Connection: close',url]
    note(shlex.join(args))
    r=sp.run(args,capture_output=True,timeout=10)
    (o/(key+'.http')).write_bytes(r.stdout)
    (o/(key+'.err')).write_bytes(r.stderr)
    hdr,sep,body=r.stdout.partition(b'\r\n\r\n')
    status=hdr.split(b'\r\n')[0][:130].decode('latin1')
    rec={'file':key+'.http','time':now(),'guest_port':guest,'url':url,'curl_exit':r.returncode,'status':status,'body_bytes':len(body),'stderr':r.stderr.decode(errors='replace')}
    if sep and dest!='/api':
        ref=(w/'rootfs/www'/('index.html' if dest=='/' else dest[1:])).read_bytes()
        rec['body_sha256']=hashlib.sha256(body).hexdigest()
        rec['matches_firmware']=body==ref
    summary['probes'].append(rec)
    note(rec)
    if dest in ('/','/api'):
        with (o/'probes.txt').open('ab') as pf:
            pf.write((now()+' '+shlex.join(args)+'\n').encode()+r.stdout+b'\n'+r.stderr+('curl exit %d\n\n'%r.returncode).encode())
    save()
    return rec
def read_console():
    return con.read_bytes() if con.exists() else b''
def collect(data):
    for name,beg,end in [('netstat','netstat','sockets'),('ifconfig','ifconfig','netstat'),('processes','state','ifconfig'),('sockets','sockets','end')]:
        matches=re.findall(rb'\[B14:'+beg.encode()+rb'\]\r*\n(.*?)\[B14:'+end.encode()+rb'\]',data,re.S)
        (o/(name+'.txt')).write_bytes(b'\n'.join(matches))
    return data.count(b'[B14:end]')
(o/'probes.txt').write_bytes(b'')
with (o/'qemu.stderr.log').open('wb') as err, (o/'monitor.log').open('wb') as mon:
    note(shlex.join(cmd))
    p=sp.Popen(cmd,stdin=sp.PIPE,stdout=mon,stderr=err)
    try:
        summary['pid']=p.pid
        note('PID',p.pid)
        save()
        started=time.monotonic()
        prev=0
        while time.monotonic()-started<105 and p.poll() is None:
            data=read_console()
            if b'Kernel panic' in data or len(data)>4*1024*1024:
                note('panic or console limit')
                time.sleep(1)
                break
            count=data.count(b'[B14:end]')
            if count>prev:
                prev=collect(data)
                note('sample',count)
                if count in (1,3):
                    ss=sp.run(['ss','-lntp','( sport = :%d or sport = :%d )'%tuple(ports.values())],capture_output=True)
                    with (o/'ss-host.txt').open('ab') as f: f.write(ss.stdout+ss.stderr)
                    if sum(('pid=%d,'%p.pid).encode() in line for line in ss.stdout.splitlines())!=len(ports):
                        note('No QEMU socket ownership confirmation, stopping')
                        break
                    for port in ports:
                        rec=probe('t'+str(count),port)
                        if count==3 and rec.get('matches_firmware'): probe('t3',port,'/asset-manifest.json')
                if count>=3:
                    if os.environ.get('CHECK_ASSETS')=='yes':
                        page=(w/'rootfs/www/index.html').read_text()
                        for path in re.findall(r'(?:src|href)="(/(?:static/(?:css|js)/[a-zA-Z0-9.]+|manifest.json|faviconTrendnet.ico))"',page):
                            probe('t3',80,path)
                        probe('t3',80,'/api')
                    break
            time.sleep(0.35)
        note('serial samples',collect(read_console()))
    finally:
        if p.poll() is None:
            note('monitor quit')
            try:
                p.stdin.write(b'quit\n')
                p.stdin.flush()
                p.wait(timeout=5)
            except (BrokenPipeError,sp.TimeoutExpired):
                p.terminate()
                try: p.wait(timeout=5)
                except sp.TimeoutExpired: p.kill();p.wait()
        note('exit',p.returncode)
        summary.update(end=now(),qemu_exit=p.returncode,serial_samples=collect(read_console()))
        save()
log.close()

