import os,sys,signal,subprocess as sp,time,socket,shlex,re,json
from pathlib import Path
from datetime import datetime,timezone
def now():
    return datetime.now(timezone.utc).isoformat()
mode=sys.argv[1]
assert mode in ("direct","vendor","compat","media","static","paths","sdk","sensor","autoconf")
base=Path("out")/mode
base.mkdir(exist_ok=False)
kernel=Path.home()/"datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=s.getsockname()[1]
ip="192.168.0.158"
guestport=8081 if mode=="static" else 80
cmd=["qemu-system-arm","-name","B05-18-"+mode,"-machine","virt,highmem=off","-cpu","cortex-a15","-accel","tcg","-m","256","-smp","1","-no-reboot","-display","none","-monitor","none","-serial","stdio","-kernel",str(kernel),"-initrd","_work/rootfs.cpio.gz","-append","console=ttyAMA0,115200 rdinit=/init panic=-1 loglevel=7 labmode="+mode,"-netdev",f"user,id=n0,restrict=on,net=192.168.0.0/24,host=192.168.0.2,dhcpstart=192.168.0.158,hostfwd=tcp:127.0.0.1:{port}-{ip}:{guestport}","-device","virtio-net-device,netdev=n0"]
stats={"mode":mode,"start":now(),"command":shlex.join(cmd),"host_port":port,"guest":ip+":"+str(guestport),"probes":[]}
def save():
    (base/"results.json").write_text(json.dumps(stats,indent=2)+"\n")
def stop(sig,frame):
    raise SystemExit(128+sig)
for x in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
    signal.signal(x,stop)
log=base/"console.log"
with log.open("wb") as console,(base/"qemu.stderr").open("wb") as err,(base/"probes.txt").open("wb") as probes,(base/"netstat.txt").open("wb") as net:
    vm=sp.Popen(cmd,stdin=sp.PIPE,stdout=console,stderr=err)
    try:
        stats["pid"]=vm.pid
        save()
        seen=set()
        deadline=time.monotonic()+95
        while vm.poll() is None:
            if time.monotonic()>deadline:
                stats["timeout"]=True
                break
            data=log.read_bytes()
            if len(data)>12*1024*1024:
                stats["limit"]="serial"
                break
            for mark in re.findall(rb'\[lab\] ready (\w+)\r?\n',data):
                if mark in seen: continue
                seen.add(mark)
                tag=mark.decode()
                block=re.search(rb'--- BEGIN NETSTAT '+mark+rb' ---\r?\n(.*?)--- END NETSTAT '+mark+rb' ---',data,re.S)
                if block:
                    (base/(tag+".netstat")).write_bytes(block[1])
                    net.write(block[0]+b'\n')
                ss=sp.run(["ss","-lntp","sport","=",":"+str(port)],capture_output=True,timeout=5)
                (base/(tag+".host-ss")).write_bytes(ss.stdout+ss.stderr)
                paths=["/"]
                if mode=="static":
                    paths+=["/firstpage.html","/update.html"]
                elif block and re.search(rb":80\s+.*LISTEN",block[1]):
                    paths.append("/update.html")
                for path in paths:
                    name=tag+"-"+("root" if path=="/" else path.strip("/").split(".")[0])
                    args=["curl","-q","--noproxy","*","--http1.1","-sS","--raw","-i","--connect-timeout","2","--max-time","5","-H","Host: "+ip,"-H","Connection: close",f"http://127.0.0.1:{port}"+path]
                    result=sp.run(args,capture_output=True,timeout=8)
                    (base/(name+".http")).write_bytes(result.stdout)
                    (base/(name+".stderr")).write_bytes(result.stderr)
                    probes.write(b"$ "+shlex.join(args).encode()+b"\n"+result.stdout+result.stderr+f"\n[exit={result.returncode}]\n".encode())
                    stats["probes"].append(dict(time=now(),tag=tag,path=path,rc=result.returncode,bytes=len(result.stdout),status=result.stdout.split(b"\r\n",1)[0][:160].decode("latin1"),error=result.stderr.decode("utf8","replace")))
                save()
                vm.stdin.write(b"ok\n")
                vm.stdin.flush()
            time.sleep(.15)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(5)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        stats["end"]=now()
        stats["exit"]=vm.returncode
        save()
        print(json.dumps(stats,indent=2))
