#!/usr/bin/env python3
"""Run a single disposable MIPS Malta machine using only the extracted tree and local kernel."""
import os, sys, time, gzip, subprocess as sp, socket, stat, signal, shlex, re, json
from pathlib import Path
base = Path(__file__).resolve().parent.parent
os.chdir(base)
src = base / "out"
out = Path(os.environ.get("OUT",src)).resolve()
if out != src and src not in out.parents:
    sys.exit("Output must be in out/")
work = base / "_work"
root = work / "rootfs"
kernels = Path.home() / "datasets/kernels/mipseb"
kernel = kernels / "vmlinux-4.19.0-21-4kc-malta"
stage = sys.argv[1]
if stage not in {"plain","config","lan","ui"}:
    sys.exit("stage must be plain, config, lan or ui")
long_run = stage in {"lan","ui"}
prefix = stage + "-"
def dest(ext):
    return out / (prefix + ext)
def report(name, text):
    dest(name).write_text(text)
def handle(signum, frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig,handle)
# newc, uid/gid 0. Read symlink targets as strings only.
initrd = work / "boot.cpio.gz"
with gzip.open(initrd, "wb", compresslevel=2) as archive:
    inode = 0
    def add(name, mode, data=b"", device=(0,0)):
        global inode
        inode += 1
        name = os.fsencode(name)+b"\x00"
        fields = (inode,mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,len(data),0,0,*device,len(name),0)
        header = b"070701" + b"".join(b"%08x" % v for v in fields)+name
        archive.write(header + b"\0"*(-len(header)%4))
        archive.write(data + b"\0"*(-len(data)%4))
    for path in sorted(root.rglob("*")):
        if stage=="ui" and str(path.relative_to(root))=="sbin/reboot":
            add("sbin/reboot",0o100755,(src/"guest-reboot.sh").read_bytes())
            continue
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            data = os.fsencode(os.readlink(path))
        elif stat.S_ISREG(mode):
            data = path.read_bytes()
        elif stat.S_ISDIR(mode):
            data = b""
        else:
            raise ValueError(path)
        add(str(path.relative_to(root)),mode,data)
    add("dev/console",stat.S_IFCHR | 0o600,device=(5,1))
    add("dev/null",stat.S_IFCHR | 0o666,device=(1,3))
    for mod in ("mii.ko","pcnet32.ko"):
        add(mod,0o100600,(kernels/"modules"/mod).read_bytes())
    if stage != "plain":
        add("lib/b14-mtd.so",0o100755,(work/"b14-mtd.so").read_bytes())
        add("b14-mtd",0o100444,b'dev:    size   erasesize  name\nmtd0: 00100000 00010000 "Config"\n')
        add("nor-blank",0o100600,b"\xff"*1048576)
    add("init",0o100755,(src/"guest-init.sh").read_bytes())
    add("TRAILER!!!",0)
def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]
ports = {80:port(),443:port()}
while len(set(ports.values()))!=2:
    ports[443]=port()
ip="192.168.1.2"
network="user,model=pcnet,restrict=on,net=192.168.1.0/24,host=192.168.1.254"
for public,local in ports.items():
    network+=",hostfwd=tcp:127.0.0.1:%d-%s:%d"%(local,ip,public)
cmd=["qemu-system-mips","-M","malta","-cpu","24Kf","-m","256","-display","none",
     "-serial","stdio","-monitor","none","-no-reboot","-kernel",str(kernel),
     "-initrd",str(initrd),"-append","console=ttyS0,115200 rdinit=/init rootfstype=ramfs stage="+stage,
     "-nic",network]
if long_run:
    cmd+=["-serial","file:"+str(dest("guest.log"))]
report("qemu.txt",shlex.join(cmd)+"\n")
def probe(guestport):
    proto="http" if guestport==80 else "https"
    local=ports[guestport]
    args=["curl","-q","--noproxy","*","--http1.1","--raw","--connect-timeout","3","--max-time","5",
          "-isS","-H","Host: "+ip,"-H","Connection: close"]
    if guestport==443:
        args+=["-k"]
    args+=[proto+"://127.0.0.1:%d/"%local]
    r=sp.run(args,capture_output=True)
    dest(proto+".raw").write_bytes(r.stdout)
    dest(proto+".err").write_bytes(r.stderr)
    with dest("probes.txt").open("ab") as f:
        f.write(("$ "+shlex.join(args)+"\n").encode()+r.stdout+b"\n"+r.stderr+("exit=%d\n"%r.returncode).encode())
def listeners():
    report("ss-host.txt",sp.check_output(["ss","-ltnp","sport = :%d or sport = :%d"%(ports[80],ports[443])],text=True))
def trace():
    return dest("console.log").read_bytes()
dest("probes.txt").write_bytes(b"")
def extract(label,ext):
    b=label.encode()
    m=re.search(b"=== B14 "+b+b" ===\r*\n(.*?)=== B14 end "+b+b" ===",trace(),re.S)
    if m:
        dest(ext).write_bytes(m.group(1))
for tries in range(12):
    if sp.run(["pgrep","qemu-system"],stdout=sp.DEVNULL).returncode==1:
        break
    time.sleep(2)
if sp.run(["pgrep","-af","^([^ ]*/)?qemu-system-[^ ]+ .*"+str(work)+"/"]).returncode==0:
    sys.exit("A VM from this run is still active.")
start=time.monotonic()
with dest("console.log").open("wb") as serial, dest("qemu.err").open("wb") as err:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=serial,stderr=err)
    print(stage,vm.pid,ports,flush=True)
    try:
        probed=False
        while vm.poll() is None and time.monotonic()-start < (205 if long_run else 75):
            buf=trace()
            if not probed and (b"=== B14 probes ===" in buf or time.monotonic()-start>(180 if long_run else 48)):
                listeners()
                for guest in ports:
                    probe(guest)
                if stage=="ui" and b"Location: /login.asp" in dest("http.raw").read_bytes():
                    # Separate follow-up to the observed LAN login page. No credentials.
                    request=["curl","-q","--noproxy","*","--http1.1","--raw","--connect-timeout","3",
                             "--max-time","6","-isS","-H","Host: "+ip,"-H","Connection: close",
                             "http://127.0.0.1:%d/login.asp"%ports[80]]
                    response=sp.run(request,capture_output=True)
                    dest("login.raw").write_bytes(response.stdout)
                    dest("login.err").write_bytes(response.stderr)
                    report("login.exit",str(response.returncode)+"\n")
                probed=True
            if b"=== B14 done ===" in buf or b"Kernel panic" in buf:
                break
            time.sleep(.4)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:
                vm.wait(timeout=6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        report("run.json",json.dumps(dict(stage=stage,pid=vm.pid,guest_ip=ip,host_ports=ports,
             exit=vm.returncode,seconds=round(time.monotonic()-start,2),observed_done=b"=== B14 done ===" in trace()),indent=2)+"\n")
        for label,ext in (("netstat","netstat.txt"),("init listeners","netstat-init.txt"),("netstat2","netstat-end.txt")):
            extract(label,ext)
print(dest("run.json").read_text())
