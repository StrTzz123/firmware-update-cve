"""Assemble a newc initramfs without mknod or following target symlinks."""
import gzip, os, re, stat, struct, zlib, subprocess
from pathlib import Path

work=Path('_work')
root=work/'rootfs'
modules=Path.home()/'datasets/kernels/arm_virt/modules'
image=next((work/'volumes/ubi.bin').glob('*_vol-ubi_rootfs.ubifs'))
modes={}
for line in subprocess.check_output(['unsquashfs','-lln',str(image)],text=True).splitlines():
    m=re.match(r'^(\S{10})\s+(\d+)/(\d+)\s+.*? squashfs-root/(.*)$',line)
    if not m: continue
    mode,uid,gid,name=m.groups()
    perms=sum(1<<(8-i) for i,c in enumerate(mode[1:]) if c not in '-ST')
    for i,mask in ((3,0o4000),(6,0o2000),(9,0o1000)):
        if mode[i] in 'sStT':perms|=mask
    modes[name.split(' -> ')[0]]=(perms,int(uid),int(gid))
print('Original entries:',len(modes))
seen=set()
def entry(name,mode,data=b'',uid=0,gid=0,mtime=0,major=0,minor=0):
    assert name not in seen and not name.startswith('/') and '..' not in Path(name).parts,name
    seen.add(name)
    n=os.fsencode(name)+b'\0'
    fields=[len(seen),mode,uid,gid,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,major,minor,len(n),0]
    h=b'070701'+b''.join(b'%08x'%i for i in fields)+n
    out.write(h+b'\0'*(-len(h)%4)+data+b'\0'*(-len(data)%4))
def tree(src,prefix):
    for f in sorted(os.scandir(src),key=lambda a:a.name):
        path=Path(f.path)
        s=f.stat(follow_symlinks=False)
        rel=path.relative_to(root).as_posix()
        mode,uid,gid=modes[rel]
        data=b''
        if stat.S_ISLNK(s.st_mode):data=os.fsencode(os.readlink(path))
        elif stat.S_ISREG(s.st_mode):data=path.read_bytes()
        else:assert stat.S_ISDIR(s.st_mode)
        entry(prefix+rel,stat.S_IFMT(s.st_mode)|mode,data,uid,gid,int(s.st_mtime))
        if stat.S_ISDIR(s.st_mode):tree(path,prefix)
with gzip.open(work/'boot.cpio.gz','wb',compresslevel=2) as out:
    tree(root,'')
    print('Unextracted entries:', sorted(set(modes)-seen))
    assert set(modes)-seen=={'dev/console'}
    entry('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
    entry('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
    entry('rom/etc',stat.S_IFDIR|0o755)
    tree(root/'etc','rom/')
    entry('lab',stat.S_IFDIR|0o755)
    for f in ['entry.sh','observe.sh']:
        entry('lab/'+f,stat.S_IFREG|0o755,(Path('out')/('observe-stock.sh' if f=='observe.sh' and os.environ.get('EXTENDED')=='2' else 'observe-extended.sh' if f=='observe.sh' and os.environ.get('EXTENDED')=='1' else f)).read_bytes())
    for m in ['virtio_mmio','virtio_console','failover','net_failover','virtio_net']:
        entry('lab/'+m+'.ko',stat.S_IFREG|0o644,(modules/(m+'.ko')).read_bytes())
    if os.environ.get('EXTENDED') in ('1','2'):
        entry('etc/rc.d/S99zz_lab_end',stat.S_IFREG|0o755,b'#!/bin/sh\ntouch /lab/rc-complete\n')
    entry('TRAILER!!!',0)
print('newc records:',len(seen),'gzip bytes:',(work/'boot.cpio.gz').stat().st_size)
img=(work/'vendor-kernel').read_bytes()
addr=0x41208000
h=struct.pack('>7I4B32s',0x27051956,0,0,len(img),addr,addr,zlib.crc32(img),5,2,2,0,b'OpenWrt 4.4.60 (from kernel FIT)')
(work/'vendor.uImage').write_bytes(h[:4]+struct.pack('>I',zlib.crc32(h))+h[8:]+img)
cfg=img.find(b'IKCFG_ST')
if cfg>=0:
    k=gzip.decompress(img[cfg+8:img.index(b'IKCFG_ED',cfg)]).decode()
    Path('out/vendor-config.txt').write_text('\n'.join(l for l in k.splitlines() if re.search(r'CONFIG_(PHYS_OFFSET|ARCH_(QCOM|VIRT)|VIRTIO|ARM_PATCH_PHYS_VIRT|ARM_APPENDED_DTB|ARM_ATAG_DTB_COMPAT|BLK_DEV_INITRD|SERIAL_AMBA_PL011|SERIAL_EARLYCON|CMDLINE|KERNEL_GZIP|ARM_GIC|ARM_PSCI|DEBUG_LL|SERIAL_MSM|DEVTMPFS|MEMORY_START|AUTO_ZRELADDR|RD_GZIP)',l))+'\n')
