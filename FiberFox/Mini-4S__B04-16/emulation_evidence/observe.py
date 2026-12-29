#!/usr/bin/env python3
"""Repeat the probe with read-only guest snapshots after boot, before runtime close."""
import os, sys, subprocess as sp, json
from pathlib import Path
base=Path(os.environ["BASE"])
dest=Path(os.environ["OUT"])/"observed"
dest.mkdir(exist_ok=True)
sys.path.insert(0,str(base))
import emu_boot_probe as probe
class ObservedRuntime(probe.FamilyLiveRuntime):
    def boot(self,*args,**kwargs):
        info=super().boot(*args,**kwargs)
        statuses={}
        for name,cmd in [('netstat.txt','/bin/busybox netstat -lntup; cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6'),
                         ('ps.txt','/bin/busybox ps'),('ifconfig.txt','/bin/busybox ifconfig -a'),('dmesg.log','/bin/busybox dmesg')]:
            code,output=self.vm.run_cmd(cmd,timeout=20)
            (dest/name).write_text(output)
            statuses[name]=dict(cmd=cmd,exit=code)
        port=int(info["host_port"])
        ss=sp.check_output(['ss','-ltnp','sport','=',':'+str(port)])
        (dest/'ss.txt').write_bytes(ss)
        cmd=['curl','-q','--noproxy','*','-sSiv','--max-time','6','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port}/']
        with (dest/'probes.txt').open('wb') as stream:
            statuses['probes.txt']=dict(cmd=cmd,exit=sp.run(cmd,stdout=stream,stderr=sp.STDOUT,timeout=10).returncode)
        (dest/'commands.json').write_text(json.dumps(statuses,indent=2)+'\n')
        return info
probe.FamilyLiveRuntime=ObservedRuntime
sys.argv=['emu_boot_probe.py','--rootfs',str(Path(os.environ["W"])/"rootfs"),'--probe','GET /','--json',str(dest/'boot.json')]
sys.exit(probe.main())
