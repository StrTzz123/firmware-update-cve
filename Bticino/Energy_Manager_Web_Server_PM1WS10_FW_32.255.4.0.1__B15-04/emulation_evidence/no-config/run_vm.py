import json, os, re, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path
from datetime import datetime, timezone
work=Path(os.environ["WORK"])
dest=Path(os.environ["OUT"])
kernel=Path(os.environ["K"])/"vmlinuz-6.1.0-50-armmp"
if len(sys.argv)>1:
    dest=dest/sys.argv[1]
    dest.mkdir(exist_ok=True)
os.environ["HOME"]=str(work)
def now(): return datetime.now(timezone.utc).isoformat()
def stop(*_): raise SystemExit(125)
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,stop)
sockets={}
for port in [80,443,8080,8443]:
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    sockets[port]=sock
ports={g:s.getsockname()[1] for g,s in sockets.items()}
net="user,id=n0,restrict=on,ipv6=off"+''.join(f",hostfwd=tcp:127.0.0.1:{h}-10.0.2.15:{g}" for g,h in ports.items())
argv=["qemu-system-arm","-no-user-config","-M","virt,highmem=off","-cpu","cortex-a15","-m","1024","-smp","2","-accel","tcg",
      "-display","none","-serial","stdio","-monitor","none","-no-reboot","-kernel",str(kernel),
      "-initrd",str(work/"guest.cpio"),"-append","console=ttyAMA0 earlycon=pl011,0x9000000 rdinit=/init rootfstype=ramfs panic=1",
      "-netdev",net,"-device","virtio-net-device,netdev=n0","-device","virtio-rng-device"]
(dest/"qemu.cmd").write_text(shlex.join(argv)+"\n")
meta={"started":now(),"forwards_host_to_guest":{str(h):g for g,h in ports.items()},"curl":[]}
def save(): (dest/"vm.json").write_text(json.dumps(meta,indent=2)+"\n")
def probe():
    with (dest/"ss-host.txt").open("wb") as f:
        sp.run(["ss","-lntp","("+" or ".join(" sport = :"+str(h)+" " for h in ports.values())+")"],stdout=f,stderr=sp.STDOUT)
    with (dest/"probes.txt").open("wb") as f:
        for g,h in ports.items():
            if vm.poll() is not None: break
            scheme="https" if g in [443,8443] else "http"
            cmd=["curl","-q","--noproxy","*","--http1.1","-ivk","--raw","--connect-timeout","2","--max-time","3","-H","Host: 10.0.2.15","-H","Connection: close",f"{scheme}://127.0.0.1:{h}/"]
            f.write(f"\n--- {now()} guest={g} ---\n$ {shlex.join(cmd)}\n".encode()); f.flush()
            code=sp.run(cmd,stdout=f,stderr=sp.STDOUT).returncode
            f.write(f"\ncurl_exit={code}\n".encode())
            meta["curl"].append(dict(guest=g,host=h,exit=code))
            save()
con=dest/"console.log"
for s in sockets.values(): s.close()
with con.open("wb") as serial:
    vm=sp.Popen(argv,cwd=work,stdin=sp.DEVNULL,stdout=serial,stderr=sp.STDOUT)
    begin=time.monotonic()
    try:
        meta["pid"]=vm.pid
        save()
        while vm.poll() is None:
            raw=con.read_bytes()
            if not meta["curl"] and b"== CURL WINDOW ==" in raw:
                probe()
            if time.monotonic()-begin>185:
                meta["timeout"]=True
                break
            time.sleep(.4)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        meta.update(finished=now(),qemu_rc=vm.returncode,elapsed_s=round(time.monotonic()-begin,2))
        save()
        raw=con.read_bytes()
        (dest/"netstat.txt").write_bytes(b"".join(re.findall(rb"== NETSTAT BEGIN .*?== NETSTAT END ==\r*\n",raw,re.S)))
        (dest/"java.log").write_bytes(b"".join(re.findall(rb"== JVM OUTPUT BEGIN ==\r*\n(.*?)== JVM OUTPUT END ==",raw,re.S)))
        print(json.dumps(meta,indent=2))
