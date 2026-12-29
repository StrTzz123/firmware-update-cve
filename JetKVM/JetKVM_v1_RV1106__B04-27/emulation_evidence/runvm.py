"""Boot one ARM virt VM, read its serial shell and make one local HTTP request."""
import datetime, json, os, re, select, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path
base=Path.cwd()
assert base == Path.home()/"lab_runs/B04-27"
work=base/"_work"
mode=sys.argv[1]
assert mode in ("ram","disk")
out=base/"out"/mode
out.mkdir(exist_ok=True)
def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=s.getsockname()[1]
kernel=Path.home()/"datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
cmd=["qemu-system-arm","-name","B04-27-"+mode,"-machine","virt","-cpu","cortex-a15","-smp","1","-m","512M","-accel","tcg",
     "-nodefaults","-no-user-config","-display","none","-monitor","none","-serial","stdio","-no-reboot",
     "-kernel",str(kernel),"-initrd",str(work/("rootfs.cpio.gz" if mode=="ram" else "disk.cpio.gz")),
     "-append","console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/qemu-preinit panic=-1",
     "-netdev",f"user,id=net0,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80",
     "-device","virtio-net-device,netdev=net0"]
if mode=="disk":
    for idx,fn in enumerate(("system-copy.img","userdata.img")):
        cmd+=["-drive",f"file={work/fn},if=none,id=d{idx},format=raw","-device",f"virtio-blk-device,drive=d{idx},serial=lab{idx}"]
(out/"qemu.cmd").write_text(shlex.join(cmd)+"\n")
meta=dict(mode=mode,start=now(),host_port=port,guest="10.0.2.15:80",probe="GET /",serial_shell=False)
log=(out/"console.log").open("wb",buffering=0)
tx=(out/"serial-input.txt").open("wb",buffering=0)
err=(out/"qemu.stderr").open("wb",buffering=0)
buf=bytearray()
def pump(duration,pat=None,offset=0):
    end=time.monotonic()+duration
    while True:
        if pat:
            match=re.search(pat,buf[offset:],re.M)
            if match: return offset+match.start(),offset+match.end()
        left=end-time.monotonic()
        if left<=0: return None
        if not select.select([vm.stdout],[],[],left)[0]: return None
        data=os.read(vm.stdout.fileno(),65536)
        if not data: return None
        log.write(data)
        buf.extend(data)
        if len(buf)>8000000: raise RuntimeError("console size limit")
def send(line):
    data=(line+"\n").encode()
    tx.write(data)
    vm.stdin.write(data)
    vm.stdin.flush()
def capture(name,cmd):
    offset=len(buf)
    tag=name.replace(".","_")
    send("echo __BEGIN_"+tag+"__; "+cmd+"; echo __END_"+tag+"__")
    first=pump(8,rb"^__BEGIN_"+tag.encode()+rb"__\r*\n",offset)
    if not first: raise RuntimeError("no start marker for "+name)
    last=pump(12,rb"^__END_"+tag.encode()+rb"__\r*\n",first[1])
    if not last: raise RuntimeError("no end marker for "+name)
    raw=bytes(buf[first[1]:last[0]])
    (out/name).write_bytes(raw)
    return raw
def stop(sig,frame):
    raise SystemExit(128+sig)
for sig in [signal.SIGHUP,signal.SIGTERM,signal.SIGINT]:
    signal.signal(sig,stop)
vm=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=err,bufsize=0,start_new_session=True)
try:
    meta["pid"]=vm.pid
    if not pump(60,rb"^# "): raise RuntimeError("serial prompt not observed in boot window")
    meta.update(serial_shell=True,shell_at=now())
    pump(9)
    send("stty -echo; export PS1=''")
    pump(.6)
    capture("identity.txt","uname -a; cat /proc/cmdline; cat /proc/1/comm; cat /version /etc/jetkvm-sku; cat /proc/uptime")
    capture("mounts.txt","cat /proc/mounts; cat /proc/partitions; ls -l /dev/block/by-name; ls -la /userdata; ls -l /userdata/jetkvm/bin/jetkvm_app /userdata/jetkvm/jetkvm_app.update /usr/bin/rk_ota")
    capture("modules.txt","cat /proc/modules")
    capture("ps.txt","ps")
    net=capture("network.txt","ifconfig -a; route -n; cat /run/udhcpc.eth0.info")
    meta["guest_ip_seen"]=b"10.0.2.15" in net
    capture("netstat.txt","netstat -lntu")
    capture("sockets.txt","for f in tcp tcp6 udp udp6; do echo /proc/net/$f; cat /proc/net/$f; done")
    curl=["curl","-q","--noproxy","*","--http1.1","--connect-timeout","3","--max-time","8","-i","-v","--raw","-H","Connection: close",f"http://127.0.0.1:{port}/"]
    (out/"curl.cmd").write_text(shlex.join(curl)+"\n")
    meta["probe_at"]=now()
    with (out/"probes.txt").open("wb") as f:
        result=sp.run(curl,stdout=f,stderr=sp.STDOUT,timeout=12)
    meta["curl_exit"]=result.returncode
    meta["probe_end"]=now()
    pump(2)
    capture("netstat-after.txt","netstat -lntu")
    capture("ps-after.txt","ps; cat /proc/uptime")
    capture("dmesg.log","dmesg")
    send("sync; poweroff -f")
    pump(6)
except BaseException as exc:
    meta["error"]=repr(exc)
    raise
finally:
    for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]:
        signal.signal(sig,signal.SIG_IGN)
    if vm.poll() is None:
        vm.terminate()
        try: vm.wait(timeout=5)
        except sp.TimeoutExpired:
            vm.kill()
            vm.wait()
    while True:
        chunk=vm.stdout.read(65536)
        if not chunk: break
        log.write(chunk)
    log.close()
    tx.close()
    err.close()
    meta.update(end=now(),qemu_exit=vm.returncode)
    txt=json.dumps(meta,indent=2)+"\n"
    (out/"result.json").write_text(txt)
    print(txt)
