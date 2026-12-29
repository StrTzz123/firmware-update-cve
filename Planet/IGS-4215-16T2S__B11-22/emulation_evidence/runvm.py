import hashlib, datetime, json, os, pathlib, re, shlex, signal, socket, subprocess as sp, sys, time
P = pathlib.Path
W = P(os.environ["W"])
D = P(os.environ["O"]) / sys.argv[1]
D.mkdir(exist_ok=True)
kernel = P.home()/"datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta"
dst = '192.168.1.254'
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
args=['/usr/bin/qemu-system-mips','-M','malta','-cpu','24Kf','-accel','tcg,thread=single','-m','256M','-smp','1','-display','none','-monitor','none','-serial','stdio','-no-reboot','-kernel',str(kernel),'-initrd',str(W/'firmware.gz'),'-append','console=ttyS0,115200 rdinit=/lab/first.sh rootfstype=ramfs loglevel=7 panic=1','-nic',f'user,model=pcnet,restrict=on,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:{port}-{dst}:80','-pidfile',str(W/'custom.pid')]
(D/'qemu.cmd').write_text(shlex.join(args)+'\n')
log=D/'console.log'
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stop(*_): raise SystemExit(128)
for sig in [signal.SIGHUP,signal.SIGINT,signal.SIGTERM]: signal.signal(sig,stop)
meta={'start_utc':now(),'host_port':port,'forward':'127.0.0.1 -> '+dst+':80','requests':[]}
def waitfor(marker,t):
    end=time.monotonic()+t
    while time.monotonic()<end and proc.poll() is None:
        if marker in log.read_bytes(): return True
        if log.stat().st_size>8_000_000: raise RuntimeError("excessive console output")
        time.sleep(.25)
    return False
def probe(label,path):
    req=['curl','-q','--noproxy','*','--http1.1','--raw','--include','--silent','--show-error','--verbose','--connect-timeout','3','--max-time','8','-H','Host: '+dst,'-H','Connection: close',f'http://127.0.0.1:{port}'+path]
    (D/(label+'.cmd')).write_text(shlex.join(req)+'\n')
    data=sp.run(req,capture_output=True,timeout=12)
    (D/(label+'.txt')).write_bytes(data.stdout)
    (D/(label+'.stderr')).write_bytes(data.stderr)
    meta['requests'].append({'utc':now(),'label':label,'path':path,'curl_exit':data.returncode,'bytes':len(data.stdout),'status':data.stdout.split(b'\r\n')[0][:90].decode('latin1')})
    print(meta['requests'][-1],flush=True)
    return data.stdout
with log.open('wb') as out, (D/'qemu.stderr').open('wb') as err:
    proc=sp.Popen(args,stdin=sp.DEVNULL,stdout=out,stderr=err)
    try:
        meta['pid']=proc.pid
        print('pid',proc.pid,'host_port',port,flush=True)
        meta['ready_marker']=waitfor(b'=== RC READY ===',42)
        if proc.poll() is None:
            with (D/'host-ss.txt').open('wb') as ss:
                sp.run(['ss','-ltnp',f'sport = :{port}'],stdout=ss,stderr=sp.STDOUT)
            body=probe('probes','/')
            if b'/cgi-bin/dispatcher.cgi?cmd=0' in body:
                login=probe('entry','/cgi-bin/dispatcher.cgi?cmd=0')
                if sys.argv[1]=='check' and b'<title>Login</title>' in login:
                    for name,resource in [('style','/login-box.css'),('button','/login-btn.png')]:
                        if resource.encode() in login:
                            raw=probe(name,resource)
                            payload=raw.partition(b'\r\n\r\n')[2]
                            asset=(W/'rootfs/sqfs/home/web'/resource[1:]).read_bytes()
                            meta['requests'][-1].update(body_matches_file=asset==payload,body_sha256=hashlib.sha256(payload).hexdigest())
                    time.sleep(12)
                    probe('repeat','/')
            time.sleep(2)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except sp.TimeoutExpired: proc.kill();proc.wait()
        meta['qemu_exit']=proc.returncode
        meta['end_utc']=now()
        (D/'vm.json').write_text(json.dumps(meta,indent=2)+'\n')
        blob=log.read_bytes()
        samples=re.findall(rb'=== BEGIN NETSTAT ===\r?\n(.*?)=== END NETSTAT ===',blob,re.S)
        if samples: (D/'netstat.txt').write_bytes(samples[-1])
        print('qemu exit',proc.returncode,flush=True)
