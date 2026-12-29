#!/usr/bin/env python3
"""Keep the harness's Unix serial connection, and mirror output under the run directory."""
import sys,os,shlex
a=['/usr/bin/qemu-system-arm']+sys.argv[1:]
out=os.environ['LAB']+'/out/'
for i,v in enumerate(a):
    if v=='-netdev' and a[i+1].startswith('user,') and 'restrict=' not in a[i+1]:
        a[i+1]+=',restrict=on'
if '-serial' in a:
    i=a.index('-serial')
    if a[i+1].startswith('unix:'):
        path=a[i+1].split(',')[0][5:]
        a[i:i+2]=['-chardev','socket,id=b11serial,path='+path+',server=on,wait=off,logfile='+out+'harness-console.log','-serial','chardev:b11serial']
with open(out+'harness-argv.txt','a') as f: print(os.getpid(),shlex.join(a),file=f)
os.execv(a[0],a)
