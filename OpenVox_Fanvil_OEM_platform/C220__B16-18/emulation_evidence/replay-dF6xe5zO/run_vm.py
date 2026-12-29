#!/usr/bin/env python3
"""Run one bounded ARM guest. All host requests stay on the local HTTP forward."""
import datetime, os, pathlib, shlex, shutil, socket, subprocess, sys, time, signal
P=pathlib.Path
w,arm=(P(os.environ[k]) for k in ("W","ARM"))
stage=sys.argv[1]
assisted=stage in ("common","extended")
extra="dhcpstart=192.168.1.179," if assisted else ""
checks=range(1,6) if assisted else range(1,4)
limit=85 if assisted else 55
if stage=="extended":
    checks=range(1,7)
    limit=205
out=P(os.environ["OUT"])/stage
out.mkdir(exist_ok=True)
def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
def note(line):
    with (out/"run.txt").open("a") as f:
        print(stamp(),line,file=f)
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=s.getsockname()[1]
args=[shutil.which("qemu-system-arm"),"-name","B16-18-"+stage,"-M","virt,highmem=off","-cpu","cortex-a15","-m","512M","-accel","tcg","-nodefaults","-display","none","-monitor","none","-no-reboot","-serial","stdio","-kernel",str(arm/"vmlinuz-6.1.0-50-armmp"),"-initrd",str(w/(stage+".cpio.gz")),"-append","console=ttyAMA0,115200 rdinit=/lab-init panic=2 loglevel=7","-netdev",f"user,id=lan,restrict=on,net=192.168.1.0/24,host=192.168.1.2,{extra}hostfwd=tcp:127.0.0.1:{port}-192.168.1.179:80","-device","virtio-net-device,netdev=lan","-device","virtio-rng-device"]
(out/"run.txt").write_text("")
note(shlex.join(args))
(out/"port.txt").write_text(str(port)+"\n")
def probe(n,path):
    cmd=["curl","-q","--noproxy","*","--http1.1","--raw","-sS","-i","--connect-timeout","2","--max-time","4","-H","Host: 192.168.1.179","-H","Connection: close",f"http://127.0.0.1:{port}"+path]
    note(shlex.join(cmd))
    r=subprocess.run(cmd,capture_output=True,timeout=7)
    (out/(n+".http")).write_bytes(r.stdout)
    (out/(n+".err")).write_bytes(r.stderr)
    note(f"{n} curl rc={r.returncode} bytes={len(r.stdout)}")
    with (out/"probes.txt").open("ab") as f:
        f.write(("$ "+shlex.join(cmd)+"\n").encode()+r.stdout+r.stderr+f"\n[curl exit={r.returncode}]\n".encode())
    return r.stdout.startswith(b"HTTP/")
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
    signal.signal(sig,stop)
(out/"probes.txt").write_bytes(b"")
log=out/"console.log"
with log.open("wb",buffering=0) as f,(out/"qemu.stderr").open("wb") as err:
    p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=f,stderr=err)
    try:
        note(f"pid={p.pid}")
        serviced=False
        started=time.monotonic()
        for i in checks:
            while p.poll() is None and time.monotonic()-started < limit:
                if f"=== END SNAPSHOT {i} ===".encode() in log.read_bytes(): break
                time.sleep(.35)
            if p.poll() is not None: break
            with (out/"host-ss.txt").open("ab") as h:
                subprocess.run(["ss","-lntp",f"sport = :{port}"],stdout=h,stderr=h)
            got_http=probe(f"root{i}","/")
            if got_http and stage=="extended" and not serviced:
                serviced=True
                probe("comm","/comm.js")
            if got_http and stage=="recovery" and not serviced:
                serviced=True
                for n,path in [("top","/html/top.html"),("upgrade","/html/upgrade.html"),("status","/cgi-bin/webconfig?page=status")]:
                    probe(n,path)
            if time.monotonic()-started >= limit: break
        time.sleep(1)
    finally:
        if p.poll() is None:
            note("stop this QEMU child with SIGTERM")
            p.terminate()
            try: p.wait(timeout=6)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        note(f"QEMU exit={p.returncode}")
raw=log.read_bytes()
with (out/"netstat.txt").open("wb") as f:
    for i in checks:
        a,b=f"=== NETSTAT {i} ===".encode(),f"=== END NETSTAT {i} ===".encode()
        if a in raw and b in raw: f.write(a+raw.split(a,1)[1].split(b,1)[0]+b+b"\r\n")
print((out/"run.txt").read_text())
