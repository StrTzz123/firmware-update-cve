#!/usr/bin/env python3
from pathlib import Path
import os,sys,shlex
o=Path(__file__).resolve().parent
a=['/usr/bin/qemu-system-mips']+sys.argv[1:]
if '-serial' in a:
    i=a.index('-serial')
    spec=a[i+1]
    assert spec.startswith('unix:')
    path=spec[5:].split(',')[0]
    a[i:i+2]=['-chardev',f'socket,id=logtty,path={path},server=on,wait=off,logfile={o}/harness-console.log','-serial','chardev:logtty']
    j=a.index('-nic')+1
    a[j]=a[j].replace('user,','user,restrict=on,',1)
    (o/'harness-argv.txt').write_text(shlex.join(a)+'\n')
    (o.parent/'_work'/'harness.pid').write_text(str(os.getpid()))
os.execv(a[0],a)
