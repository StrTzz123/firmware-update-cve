#!/usr/bin/env python3
import time, os, subprocess as sp, pathlib, socket, sys, signal, shlex
from pathlib import Path
base=Path(os.environ["RUN"])
os.chdir(base)
stage=sys.argv[1]
out=base/"out"
def path(name): return out/(stage+"-"+name)
def save(cmd,filename,limit):
    with path(filename).open('wb') as fd:
        r=sp.run(cmd, stdout=fd,stderr=sp.STDOUT,timeout=limit)
    print(f"{time.monotonic()-begin:.2f}s rc={r.returncode} {shlex.join(cmd)}",flush=True)
s=socket.socket()
s.bind(('127.0.0.1',0))
port=s.getsockname()[1]
s.close()
lan="192.168.0" if stage=="native" else "192.168.1"
argv=["/usr/bin/qemu-system-mipsel","-name","B05-13-"+stage,"-M","malta","-cpu","24Kf","-accel","tcg","-m","256","-smp","1","-display","none","-monitor","none","-no-reboot",
      "-kernel",os.path.expanduser("~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta"),
      "-initrd","_work/rootfs.cpio.gz","-append","console=ttyS0,115200 rdinit=/lab/boot loglevel=7 panic=-1",
      "-nic",f"user,model=pcnet,restrict=on,net={lan}.0/24,host={lan}.2,hostfwd=tcp:127.0.0.1:{port}-{lan}.1:80",
      "-serial","file:"+str(path("console.log")),"-serial","file:"+str(path("guest.log"))]
print(time.strftime("%FT%T%z"),shlex.join(argv),flush=True)
begin=time.monotonic()
def stop(*_): raise SystemExit(130)
for sig in [signal.SIGHUP,signal.SIGTERM]: signal.signal(sig,stop)
with path("stderr.log").open('wb') as err:
    p=sp.Popen(argv,stdin=sp.DEVNULL,stdout=err,stderr=err)
    try:
        print("QEMU pid",p.pid,flush=True)
        def wait(t):
            while time.monotonic()-begin < t:
                if p.poll() is not None: return False
                time.sleep(.25)
            return p.poll() is None
        if wait(10):
            save(["ss","-lntp",f"sport = :{port}"],"host-ss.txt",4)
        for ts in ([24,48,68] if stage=="native" else [35,80,120,145,165]):
            if not wait(ts): break
            save(["curl","-q","--noproxy","*","--http1.1","-sS","-i","--raw","--max-time","7","-H",f"Host: {lan}.1","-H","Connection: close",f"http://127.0.0.1:{port}/"],f"curl-{ts}.txt",10)
            if stage=="diag" and path(f"curl-{ts}.txt").read_bytes().lower().find(b"\r\nlocation: /index.asp\r\n")!=-1 and not path("index.txt").exists():
                save(["curl","-q","--noproxy","*","--http1.1","-sS","-i","--raw","--max-time","10","-H",f"Host: {lan}.1","-H","Connection: close",f"http://127.0.0.1:{port}/index.asp"],"index.txt",14)
        wait(73 if stage=="native" else 174)
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(5)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        print(f"QEMU pid {p.pid} reaped rc={p.returncode} elapsed={time.monotonic()-begin:.2f}s",flush=True)
