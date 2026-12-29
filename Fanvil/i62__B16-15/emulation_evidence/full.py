"""Run one ephemeral ARM VM, send GET requests only, reap the child on exit."""
import os,sys,shlex,socket,time,subprocess as sp,signal
from observe import out,base,now,probe,listeners,linked
tag=sys.argv[1]
work=base/"_work"
k=os.path.join(os.environ["KDIR"],"vmlinuz-6.1.0-50-armmp")
ip="192.168.1.179"
def stop(sig,frame):
    raise SystemExit(128+sig)
for s in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):
    signal.signal(s,stop)
ports={}
sockets=[]
for g in (80,8080):
    s=socket.socket()
    s.bind(("127.0.0.1",0))
    ports[g]=s.getsockname()[1]
    sockets.append(s)
net="user,id=nic,restrict=on,net=192.168.1.0/24,host=192.168.1.2"+''.join(f",hostfwd=tcp:127.0.0.1:{port}-{ip}:{g}" for g,port in ports.items())
args=["qemu-system-arm","-machine","virt,highmem=off","-cpu","cortex-a15","-m","512","-accel","tcg","-nodefaults","-display","none","-monitor","none","-no-reboot","-kernel",k,"-initrd",str(work/"guest.cpio.gz"),"-append","console=ttyAMA0,115200 rdinit=/init panic=3 loglevel=7","-netdev",net,"-device","virtio-net-device,netdev=nic","-device","virtio-rng-device","-serial","stdio"]
if tag=="nic":
    args[args.index("virtio-net-device,netdev=nic")]+=",mac=52:54:00:16:15:01"
    args+=["-netdev","user,id=spare,restrict=on","-device","virtio-net-device,netdev=spare,mac=52:54:00:16:15:02"]
console=out/(tag+"-console.log")
print(now(),shlex.join(args),flush=True)
for s in sockets:
    s.close()
with console.open("wb") as log:
    vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    try:
        print(now(),"pid",vm.pid,flush=True)
        start=time.monotonic()
        time.sleep(1)
        listeners(ports,tag)
        done=0
        while time.monotonic()-start < (150 if tag=="nic" else 85) and vm.poll() is None:
            raw=console.read_bytes()
            if len(raw)>16000000:
                print("Log limit reached",flush=True)
                break
            count=raw.count(b"=== B16 END ===")
            if count>done:
                print(now(),"snapshots",count,flush=True)
                done=count
                if count==2:
                    if tag=="post":
                        linked(ports,"post-8080",8080,ip)
                    for g in ((80,) if tag=="post" else (80,8080)):
                        probe(tag+"-"+str(g),ports[g],ip if g==80 else ip+":8080",["/"])
                if tag=="nic" and count==5:
                    for g in (80,8080):
                        probe(tag+"-late-"+str(g),ports[g],ip if g==80 else ip+":8080",["/"])
                if count>={"post":2, "normal":3, "nic":5}[tag]:
                    break
            time.sleep(0.5)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        print(now(),"exit",vm.returncode,flush=True)
raw=console.read_bytes()
for label,begin,end in [("ps","PS","NET"),("netstat","NET","IF"),("ifconfig","IF","FS"),("fs","FS","END")]:
    sections=raw.split(f"=== B16 {begin} ===".encode())[1:]
    (out/(tag+"-"+label+".txt")).write_bytes(b"".join(b.split(f"=== B16 {end} ===".encode())[0] for b in sections))
