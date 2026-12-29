"""Create a newc ramdisk for a QEMU-only run. Never execute the firmware on the host."""
import gzip, os, stat, sys
from pathlib import Path
base = Path.home()/'lab_runs/B15-24'
w = base/'_work'
r = w/'rootfs'
o = base/'out'
mode = sys.argv[1]
modules = Path.home()/'datasets/kernels/malta_419_modules'
ino = 0
def put(name, mode=0o100755, data=b'', dev=(0,0)):
    global ino
    ino+=1
    nm = os.fsencode(name)+b'\0'
    header = b'070701'+b''.join(f'{i:08x}'.encode() for i in
       (ino,mode,0,0,1,0,len(data),0,0,*dev,len(nm),0))
    for x in (header+nm,data):
        out.write(x); out.write(b'\0'*(-len(x)%4))
with gzip.GzipFile(str(w/(mode+'.cpio.gz')), 'wb', compresslevel=2,mtime=0) as out:
    for parent, dirs, files in os.walk(r, followlinks=False):
        dirs.sort()
        for name in dirs+sorted(files):
            p = Path(parent)/name
            rel = str(p.relative_to(r))
            m = p.lstat().st_mode
            if stat.S_ISREG(m): data=p.read_bytes()
            elif stat.S_ISLNK(m): data=os.fsencode(os.readlink(p))
            elif stat.S_ISDIR(m): data=b''
            else: raise ValueError(rel)
            if rel=='etc/inittab':
                data=b'::sysinit:/lab/begin\n'+data+b'::sysinit:/lab/finished\n'
            if mode in ('board','web','diag','ram') and rel=='usr/sbin/goahead.sh':
                assert data.count(b'\ngoahead &')==1
                data=data.replace(b'\ngoahead &',b'\nLD_PRELOAD=/lab/board.so goahead &')
            put(rel,m,data)
    for name,dev in {'console':(5,1),'null':(1,3),'ttyS0':(4,64),'ttyS1':(4,65),'zero':(1,5),'urandom':(1,9),'random':(1,8)}.items():
        put('dev/'+name,0o020600,dev=dev)
    put('lab',0o040755)
    for name in ('mii.ko','pcnet32.ko'):
        put('lab/'+name,0o100644,(modules/name).read_bytes())
    if mode!='native':
        put('lib/modules/4.19.0-21-4kc-malta',0o040755)
        for name in ('mii.ko','pcnet32.ko'):
            put('lib/modules/4.19.0-21-4kc-malta/'+name,0o100644,(modules/name).read_bytes())
    if mode in ('board','web','diag','ram'): put('lab/board.so',0o100755,(w/(mode+'.so')).read_bytes())
    put('lab/begin',data=(o/'begin.sh').read_bytes())
    monitor=o/mode/'monitor.sh'
    put('lab/monitor',data=(monitor if monitor.exists() else o/'monitor.sh').read_bytes())
    put('lab/finished',data=b'#!/bin/sh\necho "[LAB] sysinit returned"\ntouch /lab/done\n')
    put('lab/mode',data=(mode+'\n').encode())
    put('TRAILER!!!',0)
