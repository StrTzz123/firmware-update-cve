import os,sys,subprocess as sp,socket,datetime as dt,signal,time,shlex,json,re,contextlib
from pathlib import Path
w,out,kernel=map(lambda key:Path(os.environ[key]),('w','out','kernel'))
name=sys.argv[1]
dest=out/name
dest.mkdir(exist_ok=False)
def now():return dt.datetime.now().astimezone().isoformat()
with contextlib.ExitStack() as stack:
    ports={}
    for service in [80,443]:
        s=stack.enter_context(socket.socket())
        s.bind(('127.0.0.1',0))
        ports[service]=s.getsockname()[1]
ip='192.168.1.1'
nic='user,model=pcnet,restrict=on,net=192.168.1.0/24,host=192.168.1.2'
for g,h in ports.items(): nic+=f',hostfwd=tcp:127.0.0.1:{h}-{ip}:{g}'
cmd=['qemu-system-mips','-name','B06-26-'+name,'-no-user-config','-M','malta','-cpu','24Kf','-m','256','-accel','tcg','-kernel',str(kernel),'-initrd',str(w/'vm.cpio.gz'),'-append','console=ttyS0,115200 rdinit=/lab/init rootfstype=ramfs panic=0 loglevel=7','-display','none','-monitor','none','-serial','file:'+str(dest/'console.log'),'-serial','file:'+str(dest/'observer.log'),'-nic',nic,'-no-reboot','-pidfile',str(w/'vm.pid')]
def log(msg):
    print(msg,flush=True)
    with (dest/'run.log').open('a') as f: print(now(),msg,file=f)
log(shlex.join(cmd))
meta={'start':now(),'ip':ip,'guest_to_local':ports,'name':name}
def record():
    (dest/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def interrupted(sig,frame): raise KeyboardInterrupt
for sgn in [signal.SIGTERM,signal.SIGHUP]:signal.signal(sgn,interrupted)
def readlog(n):
    p=dest/n
    return p.read_bytes() if p.exists() else b''
def http(g,login=False):
    https=(g==443)
    url=('https' if https else 'http')+'://127.0.0.1:'+str(ports[g])+'/'
    if login: url+='login.html?error_status=0'
    req=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','3','--max-time','8','-v','-i','--raw','-H','Host: '+ip,'-H','Connection: close',url]
    if https and name not in ['vendor','direct']: req[2:2]=['--cacert',str(w/'server.crt')]
    suffix='-tls' if https else ''
    if login: suffix+='-login'
    log(shlex.join(req))
    with (dest/('probes'+suffix+'.txt')).open('wb') as fo,(dest/('curl'+suffix+'.log')).open('wb') as fe:
        res=sp.run(req,stdout=fo,stderr=fe)
    data=readlog('probes'+suffix+'.txt')
    meta['curl'+suffix]={'returncode':res.returncode,'bytes':len(data),'status':data.split(b'\r\n',1)[0][:96].decode('latin1')}
    log(str(meta['curl'+suffix]))
with (dest/'qemu.log').open('wb') as f:
    proc=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=f,stderr=sp.STDOUT)
    try:
        meta['pid']=proc.pid
        record()
        log(f'PID {proc.pid}')
        started=time.monotonic()
        while time.monotonic()-started<90 and proc.poll() is None:
            data=readlog('observer.log')
            if b'===== collected =====' in data or b'Kernel panic' in readlog('console.log'):break
            time.sleep(0.5)
        data=readlog('observer.log')
        meta['collected']=b'===== collected =====' in data
        stats=re.findall(rb'=== netstat begin ===\r?\n(.*?)=== netstat end ===',data,re.S)
        if stats: (dest/'netstat.txt').write_bytes(stats[-1])
        if proc.poll() is None:
            with (dest/'host-ss.txt').open('wb') as ss:
                sp.run(['ss','-ltnp',f'( sport = :{ports[80]} or sport = :{ports[443]} )'],stdout=ss,stderr=ss)
            if f'pid={proc.pid},'.encode() in readlog('host-ss.txt') and b'Kernel panic' not in readlog('console.log'):
                http(80)
                if b':443 ' in readlog('netstat.txt'):http(443)
                if name=='boardweb' and b"top.location.href='login.html?error_status=0'" in readlog('probes-tls.txt'):
                    http(443,True)
            if name=='boardweb':
                waited=time.monotonic()
                while proc.poll() is None and time.monotonic()-waited<11 and b'===== post done =====' not in readlog('observer.log'):
                    time.sleep(0.5)
            time.sleep(1)
    finally:
        if proc.poll() is None:
            log('Sending SIGTERM to own QEMU')
            proc.terminate()
            try:proc.wait(8)
            except sp.TimeoutExpired:proc.kill();proc.wait()
        meta.update(end=now(),qemu_returncode=proc.returncode)
        record()
        log('QEMU reaped, rc='+str(proc.returncode))
