#!/usr/bin/env python3
"""Run a single named TCG guest, capture serial bytes and test only the local root URL."""
import os, subprocess as sp, sys, signal, json, socket, time, shlex, datetime
from pathlib import Path
b=Path(os.environ["BASE"])
w=b/"_work"
out=Path(os.environ["OUT"])
mode=sys.argv[1]
tag=sys.argv[2] if len(sys.argv)>2 else mode
prefix=out/tag
prefix.mkdir(exist_ok=False)
def now():
    return datetime.datetime.now().astimezone().isoformat()
def onterm(*_):
    raise SystemExit(143)
signal.signal(signal.SIGTERM,onterm)
signal.signal(signal.SIGHUP,onterm)
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=s.getsockname()[1]
kernel=Path.home()/"datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
if mode in ("vendor","disk","mtd"):
    kernel=w/"Dagger/boot/zImage"
args=["qemu-system-arm","-name","B10-10-"+tag,"-no-user-config","-nodefaults","-display","none","-monitor","none","-serial","stdio","-no-reboot",
      "-accel","tcg","-M","virt,highmem=off","-cpu","cortex-a15","-smp","1","-m","512M",
      "-kernel",str(kernel),"-initrd",str(w/"initrd.cpio.gz"),"-append",
      "console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/lab-init panic=-1 -- "+mode,
      "-netdev",f"user,id=n,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80",
      "-device","virtio-net-device,netdev=n"]
if mode in ("disk","mtd"):
    with socket.socket() as t:
        t.bind(("127.0.0.1",0))
        tls=t.getsockname()[1]
    args[-3]+=f",hostfwd=tcp:127.0.0.1:{tls}-10.0.2.15:443"
    args[-1]="virtio-net-pci,netdev=n"
    if mode=="mtd":
        args[args.index("-append")+1]=args[args.index("-append")+1].replace(" -- mtd"," mtdparts=0.flash:768k(Barebox),256k(BareboxEnv),56m(Linux_main),56m(Linux_backup),15m(Config) root=/dev/mtdblock2 rootfstype=squashfs ro -- mtd")
        args += ["-drive",f"file={w}/flash.bin,if=none,readonly=on,format=raw,id=seed","-device","virtio-blk-pci,drive=seed,serial=LABSEED"]
    else:
        args += ["-drive",f"file={w}/upgrade/Dagger/Standard/WeOS-dagger-5.8.2.bin,if=none,id=os,format=raw,readonly=on",
             "-device","virtio-blk-pci,drive=os,serial=WeOS",
             "-drive",f"file={w}/{tag}.img,if=none,id=cfg,format=raw","-device","virtio-blk-pci,drive=cfg,serial=Config"]
(prefix/"qemu.cmd").write_text(shlex.join(args)+"\n")
log=prefix/"console.log"
stats=dict(mode=mode,start=now(),host_port=port,guest="10.0.2.15:80",attempts=[])
if mode in ("disk","mtd"): stats.update(host_tls_port=tls,guest_tls="10.0.2.15:443")
with log.open("wb") as serial, (prefix/"qemu.stderr").open("wb") as err:
    vm=sp.Popen(args,cwd=w,stdin=sp.DEVNULL,stdout=serial,stderr=err)
    stats["pid"]=vm.pid
    print("started",tag,vm.pid,port,flush=True)
    try:
        end=time.monotonic()+(16 if mode=="vendor" else (240 if mode in ("disk","mtd") else 68))
        while time.monotonic()<end:
            if vm.poll() is not None:
                stats["stop"]="guest exit"
                break
            raw=log.read_bytes()
            if b"=== PROBE WINDOW ===" in raw and not stats["attempts"]:
                curl=["curl","-q","--noproxy","*","--http1.1","--raw","-i","-sS","-v","--max-time","8","-H","Host: 192.168.0.1","-H","Connection: close",f"http://127.0.0.1:{port}/"]
                (prefix/"curl.cmd").write_text(shlex.join(curl)+"\n")
                with (prefix/"probes.txt").open("wb") as resp, (prefix/"curl.stderr").open("wb") as diag:
                    code=sp.call(curl,stdout=resp,stderr=diag,cwd=w)
                stats["attempts"].append(dict(method="GET",path="/",curl_rc=code,bytes=(prefix/"probes.txt").stat().st_size))
                if mode in ("disk","mtd"):
                    https=curl[:-1]+["-k",f"https://127.0.0.1:{tls}/"]
                    (prefix/"curl-https.cmd").write_text(shlex.join(https)+"\n")
                    with (prefix/"probes-https.txt").open("wb") as resp, (prefix/"curl-https.stderr").open("wb") as diag:
                        code=sp.call(https,stdout=resp,stderr=diag,cwd=w)
                    stats["attempts"].append(dict(method="GET",path="/",scheme="https",curl_rc=code,bytes=(prefix/"probes-https.txt").stat().st_size))
            if b"=== DONE ===" in raw:
                stats["stop"]="observation finished"
                break
            if len(raw)>8*1024*1024:
                stats["stop"]="log limit"
                break
            time.sleep(0.25)
        else:
            stats["stop"]="timeout"
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired:
                vm.kill()
                vm.wait()
        stats.update(exit=vm.returncode,finish=now())
        raw=log.read_bytes()
        if b"=== NETSTAT BEGIN ===" in raw and b"=== NETSTAT END ===" in raw:
            data=raw.split(b"=== NETSTAT BEGIN ===",1)[1].split(b"=== NETSTAT END ===",1)[0].lstrip(b"\r\n")
            (prefix/"netstat.txt").write_bytes(data)
        (prefix/"result.json").write_text(json.dumps(stats,indent=2)+"\n")
        print(stats,flush=True)
