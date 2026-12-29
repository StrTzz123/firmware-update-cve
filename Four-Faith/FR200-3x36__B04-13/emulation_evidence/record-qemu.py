#!/usr/bin/env python3
"""Keep the harness serial socket, also log its output, restrict guest networking."""
import os,sys,shlex
from pathlib import Path
out=Path(os.environ['LAB_OUT'])
args=['/usr/bin/qemu-system-mipsel']
it=iter(sys.argv[1:])
for a in it:
    if a == '-serial':
        sock=next(it).split(',',1)[0].removeprefix('unix:')
        args+=['-chardev',f'socket,id=logtty,path={sock},server=on,wait=off,logfile={out}/boot.console.log','-serial','chardev:logtty']
    elif a=='-nic':
        args+=['-nic',next(it)+',restrict=on,ipv6=off']
    else:
        args.append(a)
if '-kernel' in args:
    (out/'boot.qemu.txt').write_text(shlex.join(args)+'\n')
os.execv(args[0],args)
