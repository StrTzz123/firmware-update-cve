#!/usr/bin/env python3
"""Run exactly one isolated QEMU guest and collect the serial output and local GET /."""
import datetime, json, os, re, shlex, signal, socket, subprocess, sys, time
from pathlib import Path
variant = sys.argv[1]
assert variant in ("base", "confirm")
out = Path(__file__).resolve().parent
w = Path(os.environ.get("LAB_RUN_WORK", out.parent / "_work"))
d = out / variant
d.mkdir(exist_ok=True)
kernel = Path.home()/"datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
def clock():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
def stop(sig, frame):
    raise SystemExit(128+sig)
for sig in [signal.SIGHUP,signal.SIGINT,signal.SIGTERM]:
    signal.signal(sig,stop)
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port = s.getsockname()[1]
qemu = ["qemu-system-arm","-M","virt","-cpu","cortex-a15","-accel","tcg","-m","768M","-smp","2",
    "-no-reboot","-display","none","-monitor","none","-serial","file:"+str(d/"console.log"),
    "-kernel",str(kernel),"-initrd",str(w/(variant+".cpio.gz")),
    "-append","mem=768M console=ttyAMA0,115200 rdinit=/lab/labinit rootfstype=ramfs panic=0 loglevel=7",
    "-netdev","user,id=n0,restrict=on,net=192.168.0.0/24,host=192.168.0.254,dhcpstart=192.168.0.100,hostfwd=tcp:127.0.0.1:%d-192.168.0.100:80"%port,
    "-device","virtio-net-device,netdev=n0,mac=52:54:00:15:09:01"]
if variant != "base":
    qemu[qemu.index("-smp")+1] = "1"
    qemu[qemu.index("-M")+1] = "virt,highmem=off"
    qemu += ["-device","virtio-serial-device,id=vs","-chardev","file,id=rec,path="+str(d/"snapshots.log"),
             "-device","virtserialport,bus=vs.0,nr=1,chardev=rec,name=lab.capture"]
def read_serial():
    console = (d/"console.log").read_bytes()
    if variant != "base" and (d/"snapshots.log").exists():
        return console + b"\n" + (d/"snapshots.log").read_bytes()
    return console
(d/"qemu.cmd").write_text(shlex.join(qemu)+"\n")
summary = dict(variant=variant,start=clock(),host_port=port,guest="192.168.0.100:80",probes=[])
def probe(tag):
    cmd = ["curl","-q","--noproxy","*","--http1.1","--connect-timeout","2","--max-time","5","-sS","-i","-H","Host: 192.168.0.100","-H","Connection: close","http://127.0.0.1:%d/"%port]
    t = clock()
    ss = subprocess.run(["ss","-lntp","sport","=",":"+str(port)],capture_output=True)
    (d/(tag+".host-ss.txt")).write_bytes(ss.stdout+ss.stderr)
    if ("pid=%s,"%vm.pid).encode() not in ss.stdout:
        print("skipping HTTP, forward not owned by this QEMU process",flush=True)
        return
    p = subprocess.run(cmd,capture_output=True)
    (d/(tag+".http")).write_bytes(p.stdout)
    (d/(tag+".curl.stderr")).write_bytes(p.stderr)
    with (d/"probes.txt").open("ab") as f:
        f.write(("\n=== "+tag+" "+t+" ===\n$ "+shlex.join(cmd)+"\n").encode())
        f.write(p.stdout); f.write(p.stderr)
        f.write(("\n[curl exit %s]\n"%p.returncode).encode())
    result = dict(tag=tag,time=t,curl_rc=p.returncode,bytes=len(p.stdout),status=p.stdout.split(b"\r\n",1)[0][:120].decode("latin-1"),error=p.stderr.decode(errors="replace").strip())
    summary["probes"].append(result)
    print(result,flush=True)
(d/"probes.txt").write_bytes(b"")
with (d/"qemu.log").open("wb") as err:
    vm = subprocess.Popen(qemu,stdin=subprocess.DEVNULL,stdout=err,stderr=subprocess.STDOUT)
    summary["pid"] = vm.pid
    print(clock(),variant,vm.pid,port,flush=True)
    try:
        end = time.monotonic() + 155
        stages = ["early","normal"] if variant=="base" else ["early","normal","later"]
        seen = set()
        while time.monotonic() < end and vm.poll() is None:
            time.sleep(.3)
            if not (d/"console.log").exists(): continue
            log = read_serial()
            if b"Kernel panic - not syncing" in log:
                time.sleep(1)
                break
            for tag in stages:
                if tag not in seen and ("<<<READY "+tag+">>>").encode() in log:
                    seen.add(tag)
                    probe(tag)
            if stages[-1] in seen: break
        if not seen and vm.poll() is None and b"Kernel panic" not in (d/"console.log").read_bytes():
            probe("timeout")
    finally:
        summary["stopped_by_runner"] = vm.poll() is None
        if vm.poll() is None: vm.terminate()
        try: vm.wait(timeout=6)
        except subprocess.TimeoutExpired:
            vm.kill(); vm.wait()
        summary.update(end=clock(),qemu_rc=vm.returncode)
        (d/"run.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(clock(),"QEMU reaped",vm.pid,vm.returncode,flush=True)
        if (d/"console.log").exists():
            log = read_serial()
            for m in re.finditer(rb"<<<LAB (\w+) (\w+)>>>\r*\n(.*?)<<<END \2>>>",log,re.S):
                (d/(m[2].decode()+"."+m[1].decode()+".txt")).write_bytes(m[3])

