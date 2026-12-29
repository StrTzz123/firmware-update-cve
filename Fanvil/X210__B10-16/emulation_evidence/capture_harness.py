#!/usr/bin/env python3
"""Second invocation. Record the harness serial receive stream and curl before close."""
from pathlib import Path
import sys, subprocess, shlex, os
B=Path(__file__).resolve().parent.parent
O=B/'out/harness'
O.mkdir(exist_ok=True)
sys.path.insert(0,str(B))
import emu_boot_probe as probe
from experiments.mvp_guardrailed_harness.vm_substrate import MicroVmSubstrate
original=MicroVmSubstrate._connect_unix
class SerialCopy:
    def __init__(self,sock):
        self.sock=sock
    def __getattr__(self,name):
        return getattr(self.sock,name)
    def recv(self,*a,**kw):
        data=self.sock.recv(*a,**kw)
        serial.write(data)
        return data
def connect(path,timeout):
    s=original(path,timeout)
    return SerialCopy(s) if path.name=='ttyS0.sock' else s
class ReportRuntime(probe.FamilyLiveRuntime):
    def boot(self,*args,**kw):
        info=super().boot(*args,**kw)
        for name,cmd in [('netstat','netstat -lntup || netstat -ln'),('state','uname -a; ifconfig -a; ps; cat /proc/net/tcp')]:
            code,result=self.vm.run_cmd(cmd,timeout=10)
            (O/(name+'.txt')).write_bytes((result+'\n').encode('latin1','replace'))
        ss=subprocess.run(['ss','-lntp'],capture_output=True).stdout.splitlines(keepends=True)
        (O/'host-ss.txt').write_bytes(b''.join(l for l in ss if any(f'127.0.0.1:{hp} '.encode() in l for hp in info['port_forwards'].values())))
        p=info['host_port']
        cmd=['curl','-q','--noproxy','*','-sS','-i','--max-time','8','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{p}/']
        a=subprocess.run(cmd,capture_output=True)
        (O/'probes.txt').write_bytes(('$ '+shlex.join(cmd)+'\n').encode()+a.stdout+a.stderr+f'\n[curl exit={a.returncode}]\n'.encode())
        (O/'get-80-0.http').write_bytes(a.stdout)
        return info
with (O/'console.log').open('wb',buffering=0) as serial:
    MicroVmSubstrate._connect_unix=staticmethod(connect)
    probe.FamilyLiveRuntime=ReportRuntime
    sys.exit(probe.main())
