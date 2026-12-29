"""One isolated guest. Log raw guest diagnostics, host listeners and GET / results."""
import datetime, json, os, signal, shlex, socket, subprocess as sp, sys, time
from pathlib import Path
w = Path(os.environ["W"])
d = Path(os.environ["O"]) / sys.argv[1]
d.mkdir(exist_ok=True)
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port = sock.getsockname()[1]
ip = "192.168.1.2"
cmd = ["qemu-system-aarch64","-name","B09-28-observed","-machine","virt,highmem=off,gic-version=2","-cpu","cortex-a72","-accel","tcg","-smp","2","-m","1024M","-nodefaults","-display","none","-no-reboot","-monitor","none",
       "-serial","file:"+str(d/"console.log"),"-chardev","file,id=obs,path="+str(d/"observations.log"),"-device","virtio-serial-device","-device","virtconsole,chardev=obs",
       "-kernel",str(w/"image/smg200_kernel"),"-initrd",str(w/"observed.gz"),"-append","console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 root=/dev/ram0 rw rootfstype=ext2 panic=1 init=/lab-init",
       "-drive","file="+str(w/"emmc.raw")+",format=raw,if=none,id=emmc,snapshot=on","-device","virtio-blk-device,drive=emmc",
       "-netdev",f"user,id=lab,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1,hostfwd=tcp:127.0.0.1:{port}-{ip}:80","-device","virtio-net-pci,addr=0x3,netdev=lab,mac=52:54:00:09:28:01","-netdev","hubport,id=aux,hubid=28","-device","virtio-net-pci,addr=0x4,netdev=aux,mac=52:54:00:09:28:02","-object","filter-dump,id=localdiag,netdev=lab,maxlen=54,file="+str(w/"nic4.pcap")]
report = dict(start=now(),guest_ip=ip,guest_port=80,host_ip="127.0.0.1",host_port=port,probes=[])
def save():
    (d/"run.json").write_text(json.dumps(report,indent=2)+"\n")
def abort(sig,frame): raise SystemExit(128+sig)
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,abort)
(d/"qemu-command.txt").write_text(shlex.join(cmd)+'\n')
start = time.monotonic()
with (d/"qemu.log").open("wb") as log, (d/"probes.txt").open("wb") as probes, (d/"host-ss.txt").open("wb") as ss:
    p = sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    try:
        report.update(pid=p.pid)
        save()
        for t,path in [(29,"/"),(53,"/"),(57,"/login"),(76,"/"),(80,"/login"),(99,"/")]:
            try: p.wait(timeout=max(0,start+t-time.monotonic()))
            except sp.TimeoutExpired: pass
            if p.poll() is not None: break
            check=sp.run(['ss','-H','-lntp','sport','=',':'+str(port)],stdout=sp.PIPE,stderr=sp.STDOUT)
            ss.write(check.stdout); ss.flush()
            if ('pid='+str(p.pid)+',').encode() not in check.stdout:
                report["listener_error"]="Could not verify ownership of host listener"
                break
            args=["curl","-q","--noproxy","*","--http1.1","--raw","-sS","-v","--include","--connect-timeout","3","--max-time","8","-H","Host: "+ip,"-H","Connection: close",f"http://127.0.0.1:{port}{path}"]
            raw=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE)
            (d/f"curl-{t}.http").write_bytes(raw.stdout)
            (d/f"curl-{t}.stderr").write_bytes(raw.stderr)
            probes.write((f"=== {now()} T+{t}s ===\n$ "+shlex.join(args)+"\n").encode()+raw.stderr+raw.stdout+f"\nexit={raw.returncode}\n".encode())
            probes.flush()
            status=raw.stdout.split(b'\r\n',1)[0][:100].decode('latin-1')
            report["probes"].append(dict(time=now(),seconds=t,method="GET",path=path,status=status,curl_exit=raw.returncode,bytes=len(raw.stdout)))
            save()
    finally:
        report['alive_at_stop']=p.poll() is None
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=8)
            except sp.TimeoutExpired: p.kill(); p.wait()
        report.update(end=now(),exit=p.wait())
        save()
raw = (d/'observations.log').read_bytes() or (d/'console.log').read_bytes()
for mark,end,name in [('NETSTAT','SS','netstat.txt'),('SS','PS','ss.txt'),('PS','FILES','ps.txt'),('IP','NETSTAT','interfaces.txt'),('LOCAL GET','END GET','guest-http.txt'),('APP','END APP','app.txt'),('NETWORK COUNTERS','END COUNTERS','counters.txt')]:
    (d/name).write_bytes(b''.join(s.split(('--- '+end+' ---').encode())[0] for s in raw.split(('--- '+mark+' ---').encode())[1:]))
print(json.dumps(report, indent=2))
