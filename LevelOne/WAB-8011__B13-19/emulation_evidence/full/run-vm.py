#!/usr/bin/env python3
"""Single-VM launcher. Run inside the network namespace created by commands.sh."""
import os, time, signal, pathlib, subprocess as sp, shlex, hashlib, sys
P = pathlib.Path
out = P(os.environ["O"])
root = P(os.environ["R"])
work = P(os.environ["D"]) / "_work"
kernel = os.environ["K"]
port = 18139
console = out / "console.log"
observer = out / "observer.log"

def read(path):
    return path.read_bytes() if path.is_file() else b""

def log(*args):
    print(time.strftime("%FT%T%z"), *args, flush=True)

def snapshot(name):
    with (out / name).open("wb") as f:
        sp.run(["ss","-lntp","sport","=",str(port)],stdout=f,stderr=sp.STDOUT)

def curl(path, fname, raw=False):
    cmd = ["curl","-q","-sS","--noproxy","*","--connect-timeout","2","--max-time","6",
           "--http1.1","-H","Host: 192.168.188.253","-H","Connection: close"]
    if raw:
        cmd += ["-i","--raw"]
    else:
        cmd += ["-D",str(out / (fname+".headers"))]
    cmd += [f"http://127.0.0.1:{port}{path}"]
    log(shlex.join(cmd))
    with (out / fname).open("wb") as f, (out / (fname+".stderr")).open("wb") as e:
        rc=sp.run(cmd, stdout=f, stderr=e).returncode
    response=read(out/fname)
    log("curl exit",rc, "bytes",len(response), "status",(response if raw else read(out/(fname+".headers"))).split(b"\r\n")[0][:80])
    if not raw:
        vendor=read(root / "www" / ("index.html" if path=="/" else path.lstrip("/")))
        log(fname,"sha256",hashlib.sha256(response).hexdigest(),"identical to rootfs:",bool(response) and response==vendor)
    return rc

def stop(signum,frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,stop)
cmd = ["qemu-system-mips","-M","malta","-cpu","24Kf","-m","256","-accel","tcg",
       "-kernel",kernel,"-initrd",str(work/"initrd.cpio.gz"),
       "-append","console=ttyS0,115200 rdinit=/init rootfstype=ramfs panic=0 loglevel=7",
       "-display","none","-monitor","none","-no-reboot","-serial","file:"+str(console),
       "-serial","file:"+str(observer),"-nic",
       f"user,model=pcnet,restrict=on,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80",
       "-pidfile",str(work/"vm.pid")]
log(shlex.join(cmd))
with (out/"qemu.stderr.log").open("wb") as err:
    vm = sp.Popen(cmd,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT)
    try:
        log("QEMU PID",vm.pid)
        deadline = time.monotonic()+185
        probed=False
        while time.monotonic()<deadline and vm.poll() is None:
            data=read(observer)+read(console)
            if b"Kernel panic" in data:
                log("kernel panic")
                time.sleep(1)
                break
            if b"@@CURL_READY" in data and not probed:
                snapshot("host-ss.txt")
                ret=curl("/","probes.txt",True)
                if ret==0 and read(out/"probes.txt").startswith(b"HTTP/"):
                    curl("/","index.body")
                    curl("/js/config.js","config-js.body")
                    # Public desktop page URL from www/index.html. No credentials, redirects or form submissions.
                    curl("/cgi-bin/showhtml?page=login.html","desktop-page.http",True)
                probed=True
            if b"@@OBS_DONE" in data:
                log("Observer finished")
                break
            time.sleep(.4)
        else:
            log("Reached timeout or QEMU exited",vm.poll())
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(8)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        log("QEMU reaped",vm.pid,"exit",vm.returncode)
        snapshot("host-ss-after.txt")
        import re
        for src in (observer,console):
            for match in re.finditer(rb"^@@BEGIN ([\w-]+)\r*\n(.*?)^@@END \1 (\d+)\r*$",read(src),re.M|re.S):
                name=match[1].decode()
                (out/(name+".txt")).write_bytes(match[2])
                log("Guest command",name,"exit",match[3].decode())
