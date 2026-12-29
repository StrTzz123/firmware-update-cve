"""Run a single diskless Malta under TCG with one loopback-only forward."""
import contextlib, datetime, hashlib, json, os, re, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path
base=Path.cwd()
work=base/'_work'
out=Path(os.environ.get('B10_LOGDIR',base/'out'))/sys.argv[1]
out.mkdir(exist_ok=True)
kernel=Path.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def info(*s):
    print(stamp(),*s,flush=True)
def check():
    p=sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE,text=True)
    return [x for x in p.stdout.splitlines() if 'B10-24-' in x or str(work) in x]
if check(): sys.exit('B10-24 VM already running')
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
ip='192.168.188.253'
serial=out/'console.log'
obs=out/'observer.log'
cmd=['/usr/bin/qemu-system-mips','-name','B10-24-'+out.name,'-machine','malta','-cpu','24Kf','-accel','tcg','-m','256','-smp','1',
     '-no-user-config','-nodefaults','-display','none','-monitor','none','-no-reboot',
     '-serial','file:'+str(serial),'-serial','file:'+str(obs),
     '-kernel',str(kernel),'-initrd',str(work/'system.cpio.gz'),
     '-append','console=ttyS0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=7 panic=-1',
     '-netdev',f'user,id=n0,restrict=on,ipv6=off,net=192.168.188.0/24,host=192.168.188.1,hostfwd=tcp:127.0.0.1:{port}-{ip}:80',
     '-device','pcnet,netdev=n0,mac=52:54:00:10:24:01']
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
result={'guest':ip,'host_port':port,'guest_port':80,'start':stamp(),'requests':[]}
def capture(p):
    if p.poll() is not None: raise RuntimeError('VM exited')
    ss=sp.run(['ss','-lntp','sport','=',':'+str(port)],capture_output=True)
    (out/'ss-host.txt').write_bytes(ss.stdout+ss.stderr)
    if ('pid='+str(p.pid)+',').encode() not in ss.stdout: raise RuntimeError('QEMU forward owner mismatch')
    for title,path,data in [('probes','/',None),('startup-info','/cgi-bin/sys_dev','funname=9&action=2'),('login','/desktop/views/login/login.html',None),('fit-login','/desktop/views/fit/login.html',None)]:
        c=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','6','--http1.1','-sS','-i','--raw','-H','Host: '+ip,'-H','Connection: close']
        if data: c+=['-H','Content-Type: application/x-www-form-urlencoded; charset=UTF-8','--data-raw',data]
        c+=[f'http://127.0.0.1:{port}'+path]
        info(shlex.join(c))
        response=sp.run(c,capture_output=True)
        (out/(title+'.txt')).write_bytes(response.stdout)
        (out/(title+'.stderr')).write_bytes(response.stderr)
        header,sep,body=response.stdout.partition(b'\r\n\r\n')
        line=header.split(b'\r\n')[0].decode('latin1')
        entry={'method':'POST' if data else 'GET','path':path,'curl_exit':response.returncode,'status':line,'raw_bytes':len(response.stdout),'raw_body_bytes':len(body),'file':title+'.txt'}
        if sep and not data:
            target=work/'rootfs/www'/('index.html' if path=='/' else path[1:])
            entry['sha256']=hashlib.sha256(body).hexdigest()
            entry['same_as_squashfs_file']=body==target.read_bytes()
        result['requests'].append(entry)
        info(entry)
        if title=='probes' and not line.startswith('HTTP/1.1 200'): break
def sigstop(*a): raise KeyboardInterrupt
for sig in [signal.SIGHUP,signal.SIGTERM]: signal.signal(sig,sigstop)
with (out/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=err)
    result['pid']=p.pid
    info('started PID',p.pid,'127.0.0.1',port)
    try:
        t=time.monotonic()
        while p.poll() is None and time.monotonic()-t<105:
            log=obs.read_bytes() if obs.exists() else b''
            if b'[lab] PROBE_NOW' in log and not result['requests']: capture(p)
            if b'[lab] FINISHED' in log: break
            time.sleep(.4)
        if p.poll() is None and not result['requests']: capture(p)
        result['observer_done']=obs.exists() and b'[lab] FINISHED' in obs.read_bytes()
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=6)
            except sp.TimeoutExpired: p.kill(); p.wait()
        result.update(exit_code=p.wait(),stop=stamp(),still_running=check())
        info('stopped',p.pid,'exit',p.returncode,'remaining',result['still_running'])
        (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
        log=obs.read_bytes() if obs.exists() else b''
        for key in ('initial','stock','ready','final'):
            match=re.search(b'--- NETSTAT-'+key.encode()+b' ---\r*\n(.*?)--- END-'+key.encode()+b' ---',log,re.S)
            if match: (out/('netstat-'+key+'.txt')).write_bytes(match[1])
