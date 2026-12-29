#!/usr/bin/env python3
"""One QEMU child, loopback forwards, no guest egress, no shell on the monitor."""
import json, os, re, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path
out=Path(sys.argv[1]).resolve()
mode=sys.argv[2]
work=Path(os.environ["WORK"])
kernel=Path.home()/"datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
out.mkdir(exist_ok=True,parents=True)
serial=out/"console.log"
serial.write_bytes(b"")
socks=[socket.socket(),socket.socket()]
for s in socks: s.bind(("127.0.0.1",0))
ports={g:s.getsockname()[1] for g,s in zip((80,443),socks)}
net="user,id=labnet,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2"
for g,h in ports.items(): net+=f",hostfwd=tcp:127.0.0.1:{h}-192.168.0.1:{g}"
cmd=["qemu-system-arm","-name","B07-05-"+mode,"-no-user-config","-machine","virt","-cpu","cortex-a15","-accel","tcg","-m","256M","-smp","1","-nodefaults","-display","none","-monitor","none","-serial","file:"+str(serial),"-no-reboot","-kernel",str(kernel),"-initrd",str(work/"guest.cpio.gz"),"-append","console=ttyAMA0,115200 rdinit=/init rootfstype=ramfs loglevel=7 panic=0","-netdev",net,"-device","virtio-net-device,netdev=labnet","-pidfile",str(work/"vm.pid")]
if mode=="storage":
    cmd.extend(["-drive","if=none,id=appflash,format=raw,file="+str(work/"flash.img"),
                "-device","virtio-blk-device,drive=appflash"])
(out/"qemu.cmd").write_text(shlex.join(cmd)+"\n")
for s in socks: s.close()
start=time.monotonic()
info=dict(mode=mode,guest_ip="192.168.0.1",forward_to_host_loopback=ports,started=time.strftime("%FT%T%z"),probe_window=False,curl={})
def stop(*_):
    raise SystemExit(143)
for sig in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]: signal.signal(sig,stop)
with (out/"qemu.log").open("wb") as log:
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    info['pid']=vm.pid
    try:
        while time.monotonic()-start<110 and vm.poll() is None:
            data=serial.read_bytes()
            if b'== LAB probe window ==' in data:
                info['probe_window']=True
                break
            if b'Kernel panic' in data: break
            time.sleep(.25)
        if info['probe_window']:
            ss=sp.run(["ss","-ltnp","( sport = :%s or sport = :%s )"%(ports[80],ports[443])],stdout=sp.PIPE,stderr=sp.STDOUT)
            (out/"host-ss.txt").write_bytes(ss.stdout)
            with (out/"probes.txt").open("wb") as f:
                for g,scheme in [(80,"http"),(443,"https")]:
                    if vm.poll() is not None or not any(f"pid={vm.pid},".encode() in line and f"127.0.0.1:{ports[g]} ".encode() in line for line in ss.stdout.splitlines()):
                        f.write(b"VM listener could not be confirmed\n"); break
                    curl=["curl","-q","--noproxy","*","--http1.1","-sS","-i","-v","--connect-timeout","2","--max-time","5","-H","Host: 192.168.0.1","-H","Connection: close"]
                    if g==443: curl+=["-k"]
                    curl+=[f"{scheme}://127.0.0.1:{ports[g]}/"]
                    f.write(("$ "+shlex.join(curl)+"\n").encode()); f.flush()
                    with (out/(scheme+".raw")).open("wb") as body, (out/(scheme+".trace")).open("wb") as trace:
                        rc=sp.run(curl,stdout=body,stderr=trace).returncode
                    info["curl"][scheme]=rc
                    f.write((out/(scheme+".trace")).read_bytes())
                    f.write((out/(scheme+".raw")).read_bytes())
                    f.write(f"\n[curl exit {rc}]\n".encode())
            try: vm.wait(timeout=36)
            except sp.TimeoutExpired: info["shutdown_timeout"]=True
    finally:
        for sig in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]: signal.signal(sig,signal.SIG_IGN)
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        info.update(qemu_exit=vm.returncode,elapsed_s=round(time.monotonic()-start,1))
        data=serial.read_bytes()
        info["late_snapshot"]=b'== LAB finished ==' in data
        info['power_down']=b'reboot: Power down' in data
        records=re.findall(rb'== LAB sockets (?:early|ready|late) ==.*?== LAB sockets end [a-z]+ ==\r?\n',data,re.S)
        (out/"netstat.txt").write_bytes(b''.join(records))
        (out/"result.json").write_text(json.dumps(info,indent=2)+"\n")
        print(json.dumps(info),flush=True)
sys.exit(0 if info['late_snapshot'] else 1)
