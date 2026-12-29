"""Repeat the supplied probe with a serial tee and read-only observations before VM teardown."""
from pathlib import Path
import json, shlex, subprocess, sys
base = Path.home() / 'lab_runs/B12-09'
out = Path(__file__).resolve().parent
sys.path.insert(0, str(base))
import emu_boot_probe as probe
from experiments.mvp_guardrailed_harness.vm_substrate import MicroVmSubstrate as VM

connect = VM._connect_unix
boot = probe.FamilyLiveRuntime.boot

class Tee:
    def __init__(self, sock):
        self.sock = sock
    def __getattr__(self,name):
        return getattr(self.sock,name)
    def recv(self,*args,**kw):
        data = self.sock.recv(*args,**kw)
        with (out/"console.log").open("ab") as f:
            f.write(data)
        return data

def snapshot(rt, *args, **kw):
    info = boot(rt, *args, **kw)
    vm = rt.vm
    (out/"capture-qemu.txt").write_text(shlex.join(vm.proc.args)+"\n")
    (out/"capture-ports.json").write_text(json.dumps(info.get("port_forwards"), indent=2))
    with (out/"capture-details.txt").open("w") as log:
        for name,cmd in [("netstat.txt","netstat -lntup || netstat -lntu"),
                         ("network.txt","ifconfig -a"), ("ps.txt","ps"),
                         ("kernel.log","dmesg"), ("daemons.log","cat /var/mvp-family-daemon-*.log")]:
            rc, data = vm.run_cmd(cmd,timeout=20)
            (out/name).write_text(data+"\n", encoding="latin1")
            print(name,cmd,rc,file=log)
        sockets = subprocess.check_output(["ss","-lntp"],text=True).splitlines()
        (out/"host-ss.txt").write_text("\n".join(s for s in sockets if f"pid={vm.proc.pid}," in s or s.startswith("State"))+"\n")
        cmd = ["curl","-q","--noproxy","*","--max-time","10","-sS","-v","-i","--raw",
               "-H","Host: 192.168.0.1","-H","Connection: close",f"http://127.0.0.1:{info['host_port']}/"]
        with (out/"probes.txt").open("wb") as f,(out/"curl.stderr").open("wb") as e:
            print(shlex.join(cmd),subprocess.run(cmd,stdout=f,stderr=e).returncode,file=log)
        (out/"capture-qemu.stderr").write_bytes(vm.stderr_path.read_bytes())
    return info

(out/"console.log").write_bytes(b"")
VM._connect_unix = staticmethod(lambda path,timeout: Tee(connect(path,timeout)) if path.name=="ttyS0.sock" else connect(path,timeout))
probe.FamilyLiveRuntime.boot = snapshot
sys.exit(probe.main())
