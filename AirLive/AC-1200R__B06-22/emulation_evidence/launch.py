#!/usr/bin/env python3
"""One Malta process per run, isolated user networking and one localhost HTTP forward."""
import os, signal, socket, subprocess as sp, sys, time, shlex, json, re
from pathlib import Path
base = Path.cwd()
work = base/"_work"
out = Path(os.getenv("B06_RESULTS",base/"out"))/sys.argv[1]
out.mkdir(exist_ok=True)
kernel = Path.home()/"datasets/kernels/vmlinux-4.19.0-21-4kc-malta"
def check():
    rows = sp.run(["pgrep","-a","qemu-system"],stdout=sp.PIPE,text=True).stdout.splitlines()
    return [r for r in rows if str(base)+"/" in r or "-name B06-22-" in r]
if check():
    raise SystemExit("Another B06-22 instance is alive")
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port = s.getsockname()[1]
console=out/"console.log"
observer=out/"observer.log"
ip = "192.168.0.1"
args = ["qemu-system-mipsel", "-name","B06-22-"+sys.argv[1],"-no-user-config","-M","malta","-cpu","24Kf","-m","256","-accel","tcg","-no-reboot","-display","none","-monitor","none",
        "-kernel",str(kernel),"-initrd",str(work/"firmware.cpio.gz"),"-append","console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs panic=0 loglevel=7",
        "-serial","file:"+str(console),"-serial","file:"+str(observer),
        "-nic",f"user,model=pcnet,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:{port}-{ip}:80",
        "-pidfile",str(work/"vendor.pid")]
(out/"qemu.txt").write_text(shlex.join(args)+"\n")
def interrupt(*_):
    raise KeyboardInterrupt
for sig in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]:
    signal.signal(sig,interrupt)
def size(p):
    return p.stat().st_size if p.exists() else 0
t0 = time.monotonic()
meta = dict(host_port=port,guest=ip,guest_port=80,started=time.strftime("%FT%T%z"),curl=[])
with (out/"qemu.log").open("wb") as err:
    vm=sp.Popen(args,stdin=sp.DEVNULL,stdout=err,stderr=err)
    meta["pid"]=vm.pid
    print("Started",vm.pid,"on localhost",port,flush=True)
    try:
        why="timeout"
        while time.monotonic()-t0 < 115:
            if vm.poll() is not None:
                why="QEMU exited"
                break
            if max(size(console),size(observer)) > 4*1024*1024:
                why="log limit"
                break
            state = observer.read_bytes() if observer.exists() else b""
            repeat = b"RECHECK_HTTP" in state and len(meta["curl"]) == 1
            if (b"READY_FOR_CURL" in state and not meta["curl"]) or repeat:
                prefix = "repeat-" if repeat else ""
                curl=["curl","-q","--noproxy","*","--http1.1","-sv","--raw","-i","--connect-timeout","3","--max-time","6","-H","Host: "+ip,"-H","Connection: close",f"http://127.0.0.1:{port}/"]
                (out/(prefix+"curl.txt")).write_text(shlex.join(curl)+"\n")
                with (out/(prefix+"probes.txt")).open("wb") as f,(out/(prefix+"curl.stderr")).open("wb") as e:
                    rc=sp.run(curl,stdout=f,stderr=e).returncode
                data=(out/(prefix+"probes.txt")).read_bytes()
                meta["curl"].append(dict(returncode=rc,elapsed=round(time.monotonic()-t0,2),bytes=len(data),first_line=data.partition(b"\n")[0].strip().decode("latin1")))
                print("GET /",meta["curl"],flush=True)
            if b"END_OBSERVE" in state:
                why="completed"
                break
            time.sleep(0.4)
        meta["reason"]=why
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        meta.update(exit=vm.returncode,elapsed=round(time.monotonic()-t0,2),remaining=check())
        print(meta, flush=True)
        (out/"run.json").write_text(json.dumps(meta,indent=2)+"\n")
        if observer.exists():
            chunks=re.findall(rb"NET_BEGIN_\w+\r*\n(.*?)NET_END_\w+",observer.read_bytes(),re.S)
            if chunks: (out/"netstat.txt").write_bytes(chunks[-1])
            raw=observer.read_bytes()
            for name,label in (("ifconfig.txt",b"IF"),("sockets.txt",b"SOCK")):
                parts=re.findall(label+rb"_BEGIN_\w+\r*\n(.*?)"+label+rb"_END_\w+",raw,re.S)
                if parts: (out/name).write_bytes(parts[-1])
            dm=re.search(rb"DMESG_BEGIN\r*\n(.*?)DMESG_END",raw,re.S)
            if dm: (out/"dmesg.log").write_bytes(dm.group(1))
