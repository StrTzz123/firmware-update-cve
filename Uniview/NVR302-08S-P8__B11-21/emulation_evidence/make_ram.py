"""Build a newc initramfs from the extracted userland, never following guest symlinks."""
import gzip, os, stat, sys, hashlib
from pathlib import Path
mode=sys.argv[1]
assert mode in ('stock','ports','final')
root=Path('_work/latest/rootfs')
kern=Path.home()/'datasets/kernels/arm_virt'
image=Path('_work')/(mode+'.cpio.gz')
i=0
with gzip.open(image,'wb',compresslevel=2) as out:
    def put(name,md,data=b'',mtime=0,device=(0,0)):
        global i
        i+=1
        name=os.fsencode(name)+b'\0'
        vals=[i,md,0,0,2 if stat.S_ISDIR(md) else 1,int(mtime),len(data),0,0,*device,len(name),0]
        header=b'070701'+b''.join(b'%08x'%v for v in vals)+name
        out.write(header+b'\0'*(-len(header)%4))
        out.write(data+b'\0'*(-len(data)%4))
    def add(p,rel):
        st=p.lstat()
        if stat.S_ISLNK(st.st_mode): data=os.fsencode(os.readlink(p))
        elif stat.S_ISREG(st.st_mode): data=p.read_bytes()
        elif stat.S_ISDIR(st.st_mode): data=b''
        else: raise ValueError(p)
        if rel=='usr/bin/sh_lib.sh' and mode!='stock':
            marker=b'SH_LIB_GetHttpAndHttpsPort()\n{\n'
            assert data.count(marker)==1
            data=data.replace(marker,marker+Path('out/ports.inc').read_bytes())
            orig=b'    $@ >/dev/null 2>&1 &\n'
            assert data.count(orig)==1
            data=data.replace(orig,Path('out/diag-final.inc' if mode=='final' else 'out/diag.inc').read_bytes())
            Path('_work/sh_lib.ports.sh').write_bytes(data)
        if rel=='etc/inittab' and mode!='stock':
            data=data.replace(b'ttyS0::respawn:-/bin/sh',b'ttyAMA0::respawn:-/bin/sh')
            Path('_work/inittab.ports').write_bytes(data)
        if mode=='final' and rel=='usr/bin/driverinit.sh':
            for app in (b'boardagent',b'devmng'):
                src=b'    '+app+b' >/dev/null 2>&1 &'
                assert data.count(src)==1
                data=data.replace(src,b'    ( '+app+b'; echo "B11 '+app+b' exit=$?" ) >>/b11/'+app+b'.log 2>&1 &')
            Path('_work/driverinit.final.sh').write_bytes(data)
        put(rel,st.st_mode,data,st.st_mtime)
    for p in sorted(root.rglob('*')): add(p,str(p.relative_to(root)))
    for p in sorted(Path('_work/latest/activex').iterdir()): add(p,'ActiveX/'+p.name)
    put('dev/console',stat.S_IFCHR|0o600,device=(5,1))
    put('dev/null',stat.S_IFCHR|0o666,device=(1,3))
    put('b11',stat.S_IFDIR|0o755)
    put('b11/mode',stat.S_IFREG|0o644,mode.encode()+b'\n')
    for fn in ['bootstrap.sh','observe.sh']:
        data=(Path('out')/fn).read_bytes()
        if mode!='stock' and fn=='observe.sh':
            data=data.replace(b'snapshot late\n',b'snapshot late\n/bin/sh /b11/diag.sh\n')
        if mode=='final' and fn=='observe.sh':
            data=data.replace(b'if [ "$name" = mongoose ];',b'if [ "$name" = mongoose ] || [ "$name" = daemon ];')
        put('b11/'+fn,stat.S_IFREG|0o755,data)
    if mode!='stock':
        put('sbin/modprobe',stat.S_IFREG|0o755,Path('out/modprobe.sh').read_bytes())
        diag=Path('out/diag.sh').read_bytes()
        if mode=='final': diag+=b"grep -v 'char-major-' /b11/loader.log | tail -n 24\n"
        put('b11/diag.sh',stat.S_IFREG|0o755,diag)
    for mod in ['virtio_mmio','failover','net_failover','virtio_net']:
        add(kern/'modules'/(mod+'.ko'),'b11/'+mod+'.ko')
    put('TRAILER!!!',0)
print(mode,i,image,image.stat().st_size,hashlib.sha256(image.read_bytes()).hexdigest())
