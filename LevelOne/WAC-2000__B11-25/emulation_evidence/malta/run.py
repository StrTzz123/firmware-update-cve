import os,sys,pathlib,subprocess as sp,socket,shlex,time,signal,datetime,hashlib,json
P=pathlib.Path
O=P(os.environ["O"])
W=P(os.environ["W"])
def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def log(*args):
    print(utc(),*args,flush=True)
def handle(s,f):
    raise SystemExit(128+s)
for s in [signal.SIGHUP,signal.SIGTERM]:
    signal.signal(s,handle)
if str(W.parent)+'/' in sp.run(['pgrep','-a','qemu-system'],stdout=sp.PIPE,text=True).stdout:
    sys.exit("An earlier VM of this run is still active")
with socket.socket() as t:
    t.bind(("127.0.0.1",0))
    port=t.getsockname()[1]
guest="192.168.188.1"
host="127.0.0.1:"+str(port)
fw="hostfwd=tcp:"+host+"-"+guest+":80"
console=O/"console.log"
console.write_bytes(b'')
cmd=["/usr/bin/qemu-system-mipsel","-M","malta","-cpu","24Kf","-m","256","-smp","1","-accel","tcg",
     "-display","none","-monitor","none","-serial","file:"+str(console),"-serial","null","-no-reboot",
     "-kernel",str(P.home()/"datasets/kernels/vmlinux-4.19.0-21-4kc-malta"),"-initrd",str(W/"boot.cpio.gz"),
     "-append","console=ttyS0,115200 rdinit=/b11/pre rootfstype=ramfs panic=0 loglevel=7",
     "-nic","user,model=pcnet,restrict=on,net=192.168.188.0/24,host=192.168.188.2,"+fw,
     "-pidfile",str(W/"vm.pid")]
early=os.environ.get('B11_BOARD') in ('3','4','5')
full=os.environ.get('B11_BOARD')=='6'
if early or full:
    cmd.extend(["-nic","user,model=pcnet,restrict=on,net=10.7.0.0/24,mac=52:54:00:12:34:57"])
log(shlex.join(cmd))
state={"start":utc(),"host":host,"guest":guest+":80","probes":[]}
def probe(label,path):
    dest=O/("probes.txt" if label=="index" else label+".http")
    c=["curl","-q","--noproxy","*","-i","--raw","--http1.1","-sS","--connect-timeout","3","--max-time","6","-H","Host: "+guest,"-H","Connection: close","http://"+host+path]
    if label=='homepage-init':
        # The single onload request in the factory index.html. No login or update.
        c[-1:-1]=['-H','X-Requested-With: XMLHttpRequest','--data-raw','opcode=1']
    log(shlex.join(c))
    r=sp.run(c,capture_output=True)
    dest.write_bytes(r.stdout)
    (O/(label+".stderr")).write_bytes(r.stderr)
    header,_,body=r.stdout.partition(b'\r\n\r\n')
    status=header.split(b'\r\n')[0].decode('latin1')
    d={"at":utc(),"url":path,"status":status,"exit":r.returncode,"bytes":len(body),"file":dest.name}
    d['method']='POST' if label=='homepage-init' else 'GET'
    if path=="/" and body:
        d['body_identical_to_index']=body==(W/"rootfs/html/index.html").read_bytes()
        d['body_sha256']=hashlib.sha256(body).hexdigest()
    state["probes"].append(d)
    log(d,r.stderr[:160])
    return status
with (O/'qemu.stderr').open('wb') as err:
    p=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=err)
    try:
        state["pid"]=p.pid
        log("VM PID",p.pid,fw)
        deadline=time.monotonic()+(180 if full else 95)
        done=set()
        while time.monotonic()<deadline:
            time.sleep(.4)
            data=console.read_bytes()
            if p.poll()!=None or b'Kernel panic' in data:
                log('Guest requested reboot' if b'Requesting system reboot' in data else 'VM exited or panic detected')
                break
            for stage in ['READY','MID','FINAL']:
                if stage not in done and ('+++ '+stage+' END +++').encode() in data:
                    done.add(stage)
                    log('Observed',stage)
                    with (O/'host-ss.txt').open('ab') as fp:
                        sp.run(['ss','-ltnp','sport','=',':'+str(port)],stdout=fp,stderr=fp)
                    if stage=='READY':
                        status=probe('index','/')
                        if ' 200 ' in status:
                            probe('login-page','/desktop/views/login/login.html')
                            probe('setup-page','/desktop/views/setup/wizard.html')
                            if full:
                                probe('homepage-init','/cgi-bin/sysinfo')
                    elif stage=='MID':
                        probe('mid','/')
                    else:
                        probe('repeat','/')
            if 'FINAL' in done and not early:
                break
            if early and time.monotonic() > deadline-30:
                log('End of post-init observation window')
                break
        else:
            log("Timed out waiting for final snapshot")
    finally:
        if p.poll() is None:
            log('Sending SIGTERM to',p.pid)
            p.terminate()
            try: p.wait(8)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        log('VM reaped',p.pid,'return code',p.returncode)
        state.update(end=utc(),qemu_exit=p.returncode)
        (O/'result.json').write_text(json.dumps(state,indent=2)+'\n')
        data=console.read_bytes()
        for stage in ['NATIVE','READY','MID','FINAL']:
            for name,nxt in [('NETSTAT','MOUNTS'),('PS','IFCONFIG'),('IFCONFIG','NETSTAT'),('MOUNTS','END')]:
                a=('+++ '+stage+' '+name+' +++').encode()
                b=('+++ '+stage+' '+nxt+' +++').encode()
                if a in data and b in data:
                    part=data.split(a,1)[1].partition(b)[0]
                    if part.startswith(b'\r\n'): part=part[2:]
                    elif part.startswith(b'\n'): part=part[1:]
                    file=name.lower()+('' if stage=='FINAL' else '-'+stage.lower())+'.txt'
                    (O/file).write_bytes(part)
