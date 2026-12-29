#!/usr/bin/env python3
"""Run emu_boot_probe.main unchanged and record the live VM before its GET and close."""
import json,os,sys,subprocess,shlex
from pathlib import Path
o=Path(os.environ['LAB_OUT'])
b=Path(os.environ['LAB_BASE'])
sys.path.insert(0,str(b))
import emu_boot_probe as p
original=p.FamilyLiveRuntime.boot

def collect(self,*args,**kwargs):
    info=original(self,*args,**kwargs)
    (o/'mapping.json').write_text(json.dumps({k:info[k] for k in ['guest_ip','port_forwards','host_port','boot_outcome','qemu_boot_s']},indent=2)+'\n')
    vm=self.vm
    for name,cmd in [('netstat.txt','netstat -ln'),('proc.net.txt','cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6'),('ps.txt','ps'),('interfaces.txt','ifconfig -a'),('daemon.log','cat /var/mvp-family-daemon-0.log')]:
        rc,txt=vm.run_cmd(cmd)
        (o/name).write_bytes((txt+'\n').encode('latin1'))
        with (o/'guest.commands.txt').open('a') as g: print(name,rc,cmd,file=g)
    ports=info['port_forwards'].values()
    cmd=['ss','-lntp','( '+' or '.join('sport = :'+str(n) for n in ports)+' )']
    with (o/'ss.txt').open('wb') as f: subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
    cmd=['curl','-q','--noproxy','*','--max-time','12','-isSv','-H','Host: '+info['guest_ip'],'-H','Connection: close',f"http://127.0.0.1:{info['host_port']}/"]
    with (o/'probes.txt').open('wb') as fd,(o/'curl.stderr').open('wb') as err:
        ret=subprocess.run(cmd,stdout=fd,stderr=err).returncode
    (o/'curl.command').write_text(shlex.join(cmd)+'\nexit='+str(ret)+'\n')
    return info

p.FamilyLiveRuntime.boot=collect
sys.exit(p.main())
