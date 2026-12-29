"""Repeat the supplied run with a passive serial tee and diagnostics before shutdown."""
from http_capture import OUT, capture
import sys, subprocess, shlex
sys.path.insert(0,str(OUT.parent))
import emu_boot_probe as probe
from experiments.mvp_guardrailed_harness.vm_substrate import MicroVmSubstrate
orig_connect=MicroVmSubstrate._connect_unix
class Tee:
    def __init__(self,s): self.s=s
    def __getattr__(self,name): return getattr(self.s,name)
    def recv(self,*a,**kw):
        data=self.s.recv(*a,**kw)
        serial.write(data)
        return data
def connect(path,timeout):
    return Tee(orig_connect(path,timeout))
MicroVmSubstrate._connect_unix=staticmethod(connect)
original=probe.FamilyLiveRuntime.boot
def observe(rt,*args,**kwargs):
    info=original(rt,*args,**kwargs)
    (OUT/'harness_argv.txt').write_text(shlex.join(rt.vm.proc.args)+'\n')
    for filename,cmd in [('netstat.txt','netstat -lntup || netstat -ln'),
                         ('harness_ps.txt','uname -a; ifconfig -a; ps'),
                         ('harness_kernel.log','dmesg')]:
        rc,data=rt.vm.run_cmd(cmd)
        (OUT/filename).write_bytes((data+'\n').encode('latin1'))
    port=info['host_port']
    with (OUT/'host_ss.txt').open('wb') as f:
        for p in info['port_forwards'].values():
            subprocess.run(['ss','-lntp','sport','=',':'+str(p)],stdout=f,stderr=f)
    capture(port)
    return info
probe.FamilyLiveRuntime.boot=observe
with (OUT/'console.log').open('wb',buffering=0) as serial:
    sys.exit(probe.main())
