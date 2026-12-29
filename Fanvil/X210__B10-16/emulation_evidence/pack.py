#!/usr/bin/env python3
"""Build a newc initramfs for ARM virt without creating any privileged host nodes."""
from pathlib import Path
import stat,os,sys,json,difflib
B=Path.cwd()
W=B/'_work'
O=B/'out'
mode=sys.argv[1]
assert mode in ('base','ram','post')
root=W/'vol/4294967295/rootfs'
kernel=Path.home()/'datasets/kernels/arm_virt'
patches=[]
def replace(name,data):
    if mode=='base': return data
    dst=data
    if name in ('etc/init.d/nvdata','etc/init.d/userdata'):
        dst=b''.join(line.replace(b'mount -t jffs2 $mtdblock ',b'mount -t tmpfs tmpfs ')
                     if line.lstrip().startswith(b'mount -t jffs2 ') else line for line in data.splitlines(keepends=True))
    if mode=='ram' and name=='etc/init.d/onephone_apps':
        src=b'              XGUI &'
        assert data.count(src)==1
        dst=dst.replace(src,b'              ( XGUI; echo "[LAB] XGUI exit=$?" ) &')
    if mode=='post' and name=='etc/init.d/onephone_apps':
        src=b'count=`cat /var/run/postdetect`'
        assert src in data
        dst=dst.replace(src,b'echo "[LAB] simulate postdetect=1 for this run only"\n        echo 1 >/var/run/postdetect\n        '+src)
    if dst!=data:
        patches.extend(difflib.unified_diff(data.decode(errors="replace").splitlines(True),dst.decode(errors="replace").splitlines(True),'original/'+name,mode+'/'+name))
    return dst
with open(W/(mode+'.cpio'),'wb') as f:
    def pad(): f.write(b'\0'*(-f.tell()%4))
    def add(name, bits, data=b'',maj=0,minr=0):
        name=os.fsencode(name)+b'\0'
        fields=[add.ino,bits,0,0,1,0,len(data),0,0,maj,minr,len(name),0]
        add.ino+=1
        f.write(b'070701'+b''.join(b'%08x'%v for v in fields)+name)
        pad(); f.write(data); pad()
    add.ino=1
    for p in sorted(root.rglob('*')):
        n=str(p.relative_to(root))
        st=p.lstat()
        if stat.S_ISREG(st.st_mode): payload=replace(n,p.read_bytes())
        elif stat.S_ISLNK(st.st_mode): payload=os.fsencode(os.readlink(p))
        elif stat.S_ISDIR(st.st_mode): payload=b''
        else: raise ValueError(n)
        add(n,st.st_mode,payload)
    for n,(m,ma,mi) in json.loads((O/'devices.json').read_text()).items():
        add(n,int(m,8),b'',ma,mi)
    add('lab',0o40755)
    for mod in ('virtio_mmio','failover','net_failover','virtio_net'):
        add('lab/'+mod+'.ko',0o100644,(kernel/'modules'/(mod+'.ko')).read_bytes())
    for src in ('lab-init','lab-capture'):
        add(src,0o100755,(O/src).read_bytes())
    add('TRAILER!!!',0)
    f.write(b'\0'*(-f.tell()%512))
(O/(mode+'.diff')).write_text(''.join(patches))
print(mode,'CPIO',(W/(mode+'.cpio')).stat().st_size, 'bytes')
