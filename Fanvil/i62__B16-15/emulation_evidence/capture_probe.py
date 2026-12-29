"""Repeat the supplied tool with a serial tee and read-only observations before close."""
import os,sys,socket,json,traceback
from observe import base,out,listeners,linked,now
sys.path.insert(0,str(base))
import emu_boot_probe as emu
orig=socket.socket
class Capture(orig):
    def connect(self, path):
        self.console=str(path).endswith('ttyS0.sock')
        return super().connect(path)
    def recv(self,*args,**kw):
        data=super().recv(*args,**kw)
        if getattr(self,'console',False):
            serial.write(data)
        return data
socket.socket=Capture
saved_boot=emu.FamilyLiveRuntime.boot
def boot(self,*args,**kw):
    info=saved_boot(self,*args,**kw)
    print(now(),info.get("boot_outcome"),info.get("host_port"),flush=True)
    ports={int(k):v for k,v in info["port_forwards"].items()}
    listeners(ports,"harness")
    for name,cmd in [("netstat","netstat -lntup; cat /proc/net/tcp /proc/net/udp"),("ps","ps"),("ifconfig","ifconfig -a"),("dmesg","dmesg")]:
        rc,s=self.vm.run_cmd(cmd,timeout=18.0)
        (out/("harness-"+name+".txt")).write_bytes(s.encode("latin1","replace"))
        print(name,rc,flush=True)
    linked(ports,"harness",80,self.guest_ip)
    return info
emu.FamilyLiveRuntime.boot=boot
with open(out/"harness-console.log","wb",buffering=0) as serial:
    sys.exit(emu.main())
