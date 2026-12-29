"""Repeat emu_boot_probe, observing the guest before the tool closes QEMU."""
import sys, pathlib, os
from probe import OUT, snapshot
sys.path.insert(0,os.environ.get('B10_BASE',str(OUT.parent)))
import emu_boot_probe as tool
from experiments.mvp_guardrailed_harness.vm_substrate import MicroVmSubstrate
folder=OUT/'harness'
folder.mkdir(exist_ok=True)
orig_wait=MicroVmSubstrate._wait_for_text
def wait(self,needle,*a,**kw):
    result=orig_wait(self,needle,*a,**kw)
    if needle=='__MVP_READY__':
        (folder/'console.log').write_bytes(result.encode('latin1'))
    return result
MicroVmSubstrate._wait_for_text=wait
orig_boot=tool.FamilyLiveRuntime.boot
def boot(self,*a,**kw):
    info=orig_boot(self,*a,**kw)
    if info.get('ok'):
        for f,command in [('netstat','netstat -lntup || netstat -an'),('ifconfig','ifconfig -a'),('ps','ps'),('kernel','dmesg')]:
            code,txt=self._run_guest(command,timeout=20)
            (folder/(f+'.txt')).write_bytes(txt.encode('latin1',errors='replace'))
            print(command,'rc',code,file=sys.stderr)
        listeners={int(k):int(v) for k,v in info['port_forwards'].items()}
        snapshot('harness',listeners,80,self.vm.proc.pid)
    return info
tool.FamilyLiveRuntime.boot=boot
sys.exit(tool.main())
